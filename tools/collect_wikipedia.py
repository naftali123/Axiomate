"""Draw Hebrew Wikipedia sentences by the fixed rule of spec 005, plan decision 13.

Rule (also copied into the manifest): the articles linked from the Hebrew featured-articles page (redirects
followed) as rendered at its latest revision, in order of first appearance; from each, the paragraphs of the lead (before the first heading) of its latest
revision; sentences cut by the Hebrew segmenter, kind `sentence`, 4 to 40 words; drawn alternately with and without a
cue word until the quota is met.

Usage: python tools/collect_wikipedia.py [--page TITLE] [--quota N] [--sources-dir DIR] [--sentences FILE]
Network use: one request at a time, a pause of at least one second between requests, maxlag=5, exponential backoff
on HTTP 429 or a maxlag error (5 retries, then stop). Only `fetch` touches the network.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from axiomate.documents.segment_he import segment  # noqa: E402

API = "https://he.wikipedia.org/w/api.php"
USER_AGENT = "hebrew-sentence-sampler/0.1"
DEFAULT_PAGE = "ויקיפדיה:ערכים מומלצים"
DEFAULT_QUOTA = 200
MAX_PER_ARTICLE = 6
MIN_WORDS, MAX_WORDS = 4, 40
PAUSE = 1.0
MAX_RETRIES = 5

RULE = (
    "Articles: main-namespace links of the featured-articles page (redirects followed) as rendered at the recorded "
    "revision, outside navigation boxes, in order of first appearance, no duplicates, red links skipped. Paragraphs: the lead (before the first heading) of the latest revision at "
    "collection time; references, footnote marks and tables dropped. Sentences: Hebrew segmenter, kind sentence, 4 "
    "to 40 words. Cue word: a word stripped of punctuation and of a leading ו, ש, וש or כש equal to one of the "
    "cue list. Draw: walk articles and sentences in order; take a sentence when its class (with or without cue) has "
    "no more taken than the other class (cue first on a tie), at most six per article, until the quota."
)

CUES = frozenset(
    "לא אין אינו אינה אינם אינן בלי אם אז או אבל אך אולם ואילו בתנאי אלא למרות וגם".split()
)
PREFIXES = ("וש", "כש", "ו", "ש")

SKIP_CLASSES = {"reference", "mw-ref", "noprint", "mw-empty-elt"}
SKIP_TAGS = {"sup", "style", "table"}
NAV_CLASSES = {"navbox", "noprint", "metadata", "mw-editsection"}
VOID_TAGS = {"br", "img", "hr", "meta", "link", "input", "wbr", "area", "base", "col", "source", "track"}


# ---------------------------------------------------------------- network

def fetch(params: dict) -> bytes:
    """The only network call: one GET to the API, returning the body bytes unchanged."""
    query = urllib.parse.urlencode({**params, "format": "json", "maxlag": 5})
    request = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


class CollectionError(Exception):
    pass


def _is_maxlag(body: bytes) -> bool:
    try:
        data = json.loads(body)
    except ValueError:
        return False
    return isinstance(data, dict) and isinstance(data.get("error"), dict) and data["error"].get("code") == "maxlag"


def polite_request(fetch_fn, params: dict, sleep=time.sleep, state: dict | None = None) -> bytes:
    """Pause before every request after the first; retry 429 and maxlag with exponential backoff."""
    state = state if state is not None else {}
    delay = PAUSE
    for attempt in range(MAX_RETRIES + 1):
        if state.get("used"):
            sleep(delay)
        state["used"] = True
        try:
            body = fetch_fn(params)
        except urllib.error.HTTPError as error:
            if error.code != 429:
                raise
        else:
            if not _is_maxlag(body):
                return body
        delay = PAUSE * 2 ** (attempt + 1)
    raise CollectionError(f"gave up after {MAX_RETRIES} retries (HTTP 429 or maxlag) for {params}")


# ---------------------------------------------------------------- pure parts

class _LinkParser(HTMLParser):
    """Collects `/wiki/` link targets in document order, outside navigation boxes."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.targets: list[str] = []
        self._stack: list[bool] = []  # per open element: whether it starts a skipped region

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        if tag not in VOID_TAGS:
            self._stack.append(bool(classes & NAV_CLASSES))
        if tag != "a" or any(self._stack) or "new" in classes:
            return
        href = attrs.get("href") or ""
        if href.startswith("/wiki/"):
            self.targets.append(urllib.parse.unquote(href[len("/wiki/"):]))

    def handle_endtag(self, tag):
        if tag not in VOID_TAGS and self._stack:
            self._stack.pop()


def extract_links(html: str) -> list[str]:
    """Main-namespace article titles linked from rendered HTML, in order of first appearance, without duplicates."""
    parser = _LinkParser()
    parser.feed(html)
    seen, titles = set(), []
    for target in parser.targets:
        title = " ".join(target.split("#", 1)[0].replace("_", " ").split())
        if not title or ":" in title or title in seen:
            continue
        seen.add(title)
        titles.append(title)
    return titles


class _LeadParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []
        self.paragraphs: list[str] = []
        self.current: list[str] | None = None
        self.stopped = False

    @property
    def skipping(self) -> bool:
        return any(skip for _, skip in self.stack)

    def handle_starttag(self, tag, attrs):
        if self.stopped:
            return
        classes = set((dict(attrs).get("class") or "").split())
        if tag == "h2" or (tag == "div" and "mw-heading" in classes):
            self.stopped = True
            return
        if tag == "br":
            if self.current is not None and not self.skipping:
                self.current.append(" ")
            return
        if tag in VOID_TAGS:
            return
        skip = tag in SKIP_TAGS or bool(classes & SKIP_CLASSES)
        self.stack.append((tag, skip))
        if tag == "p" and not self.skipping:
            self.current = []

    def handle_endtag(self, tag):
        if self.stopped or tag in VOID_TAGS:
            return
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break
        else:
            return
        if tag == "p" and self.current is not None:
            text = " ".join("".join(self.current).split())
            if text:
                self.paragraphs.append(text)
            self.current = None

    def handle_data(self, data):
        if not self.stopped and self.current is not None and not self.skipping:
            self.current.append(data)


def extract_lead(html: str) -> str:
    """The lead's paragraphs, whitespace collapsed, joined by a blank line."""
    parser = _LeadParser()
    parser.feed(html)
    parser.close()
    return "\n\n".join(parser.paragraphs)


def lead_sentences(lead: str) -> list[dict]:
    """Sentences of kind `sentence` with 4 to 40 words, each with the up to two sentences before it in the lead
    (every sentence as cut, whatever its length)."""
    cut = [lead[s.start:s.end] for s in segment(lead, "text") if s.kind == "sentence"]
    return [
        {"text": text, "context": cut[max(0, i - 2):i]}
        for i, text in enumerate(cut)
        if MIN_WORDS <= len(text.split()) <= MAX_WORDS
    ]


def has_cue(sentence: str) -> bool:
    for raw in sentence.split():
        word = raw.strip("".join(c for c in raw if not (c.isalpha() or "֑" <= c <= "ׇ")))
        if word in CUES:
            return True
        for prefix in PREFIXES:
            if word.startswith(prefix) and word[len(prefix):] in CUES:
                return True
    return False


class Drawer:
    """The draw of decision 13, article by article."""

    def __init__(self, quota: int) -> None:
        self.quota = quota
        self.counts = {True: 0, False: 0}

    @property
    def done(self) -> bool:
        return self.counts[True] + self.counts[False] >= self.quota

    def take(self, sentences: list[dict]) -> list[dict]:
        taken = []
        for item in sentences:
            if self.done or len(taken) >= MAX_PER_ARTICLE:
                break
            cue = has_cue(item["text"])
            mine, other = self.counts[cue], self.counts[not cue]
            if mine < other or (mine == other and cue):
                self.counts[cue] += 1
                taken.append({**item, "has_cue": cue})
        return taken


def draw(articles: list[list[dict]], quota: int) -> list[list[dict]]:
    """Pure form of the draw: per article (its candidate sentences), the sentences taken."""
    drawer = Drawer(quota)
    return [drawer.take(sentences) for sentences in articles]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_sentences(path: Path, drawn: list[dict]) -> None:
    """Keep every non-wikipedia line as is, then append the drawn sentences."""
    kept = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and json.loads(line).get("origin") != "wikipedia":
                kept.append(line)
    lines = kept + [json.dumps(row, ensure_ascii=False) for row in drawn]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- collection

def collect(fetch_fn, page_title: str, quota: int, sources_dir: Path, sentences_path: Path,
            retrieved_on: str, sleep=time.sleep) -> dict:
    state: dict = {}
    sources_dir.mkdir(parents=True, exist_ok=True)

    body = polite_request(fetch_fn, {
        "action": "parse", "page": page_title, "prop": "text|revid", "formatversion": 2, "redirects": 1,
    }, sleep, state)
    (sources_dir / "page.json").write_bytes(body)
    try:
        page = json.loads(body)["parse"]
        page_html = page["text"]
    except (KeyError, TypeError, ValueError) as error:
        raise CollectionError(f"unexpected response for page {page_title!r}") from error

    drawer = Drawer(quota)
    drawn: list[dict] = []
    articles: list[dict] = []
    for title in extract_links(page_html):
        if drawer.done:
            break
        body = polite_request(fetch_fn, {
            "action": "parse", "page": title, "prop": "text|revid", "formatversion": 2, "redirects": 1,
        }, sleep, state)
        name = f"{len(articles) + 1:03d}.json"
        (sources_dir / name).write_bytes(body)
        try:
            parsed = json.loads(body)["parse"]
            revid, html = parsed["revid"], parsed["text"]
        except (KeyError, TypeError, ValueError):
            revid, html = None, ""
        taken = drawer.take(lead_sentences(extract_lead(html)))
        for item in taken:
            drawn.append({
                "id": f"w{len(drawn) + 1:03d}", "origin": "wikipedia", "article": title, "revision_id": revid,
                "has_cue": item["has_cue"], "context": item["context"], "text": item["text"],
            })
        articles.append({"title": title, "revision_id": revid, "file": name, "sha256": sha256(body),
                         "sentences_taken": len(taken)})

    manifest = {
        "rule": RULE, "page_title": page_title, "page_resolved_title": page.get("title"),
        "page_revision_id": page.get("revid"), "page_file": "page.json",
        "page_sha256": sha256((sources_dir / "page.json").read_bytes()),
        "retrieved_on": retrieved_on, "quota": quota, "articles": articles,
    }
    (sources_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_sentences(sentences_path, drawn)
    if not drawer.done:
        raise CollectionError(f"quota not met: {len(drawn)} of {quota} sentences from {len(articles)} articles")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--page", default=DEFAULT_PAGE)
    parser.add_argument("--quota", type=int, default=DEFAULT_QUOTA)
    parser.add_argument("--sources-dir", type=Path, default=ROOT / "eval" / "formal" / "sources")
    parser.add_argument("--sentences", type=Path, default=ROOT / "eval" / "formal" / "sentences.jsonl")
    args = parser.parse_args(argv)
    try:
        manifest = collect(fetch, args.page, args.quota, args.sources_dir, args.sentences, date.today().isoformat())
    except (CollectionError, urllib.error.URLError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"{sum(a['sentences_taken'] for a in manifest['articles'])} sentences from "
          f"{len(manifest['articles'])} articles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
