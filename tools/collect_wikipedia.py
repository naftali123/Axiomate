"""Draw Hebrew Wikipedia sentences by the fixed rule of spec 005, plan decision 13.

Rule (also copied into the manifest): the source is one file of a fixed Hugging Face snapshot of Hebrew Wikipedia
(SOURCE below, pinned to a dataset commit and checked by its SHA-256). Articles are taken in order of the SHA-256 of
their title, skipping titles that start with "רשימת" or contain "פירושונים". From each, the lead: the paragraphs
(separated by a blank line) before the first paragraph that holds a single line break (a section title, list or
table) or is a heading by spec 001's rule (short, with no final punctuation). Sentences are cut by the Hebrew segmenter, kind `sentence`, 4 to 40 words, with no trace of dropped text (two
spaces, a space before `, . ; : )`, a space after `(`, or an end in `:` or `..`), and drawn alternately with and
without a cue word, at most six per article, until the quota is met.

Usage: python tools/collect_wikipedia.py [--parquet FILE] [--quota N] [--sources-dir DIR] [--sentences FILE]
Without --parquet the file is downloaded from Hugging Face (about 330 MB) and its hash is checked.
Needs pyarrow (`pip install axiomate[data]`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from axiomate.documents.segment_he import segment  # noqa: E402

SOURCE = {
    "dataset": "wikimedia/wikipedia",
    "commit": "b04c8d1ceb2f5cd4588862100d08de323dccfbaa",
    "config": "20231101.he",
    "file": "20231101.he/train-00000-of-00004.parquet",
    "sha256": "da59979fa61daebe79138f074a17efc3c5d50171bdd118fc7b7bdbe03e19cf26",
    "dump_date": "2023-11-01",
    "license": "CC BY-SA 3.0 and GFDL (Wikipedia contributors)",
}
URL = f"https://huggingface.co/datasets/{SOURCE['dataset']}/resolve/{SOURCE['commit']}/{SOURCE['file']}"
DEFAULT_QUOTA = 200
MAX_PER_ARTICLE = 6
MIN_WORDS, MAX_WORDS = 4, 40
SKIP_PREFIX, SKIP_PART = "רשימת", "פירושונים"
# Where the snapshot dropped a formula or a template, the text keeps a trace of the gap.
GAP = re.compile(r"  | [,.;:)]|\( |:$|\.\.$")

RULE = (
    "Source: one file of a fixed Hugging Face snapshot of Hebrew Wikipedia, pinned to a dataset commit and checked by "
    "SHA-256. Articles: in order of the SHA-256 of the title, skipping titles that start with 'רשימת' or contain "
    "'פירושונים'. Lead: the paragraphs before the first paragraph that holds a single line break or is a heading (short, no final "
    "punctuation). Sentences: Hebrew "
    "segmenter, kind sentence, 4 to 40 words, no trace of dropped text (two spaces, a space before , . ; : ) or "
    "after (, an end in : or ..). Cue word: a word stripped of punctuation and of a leading ו, ש, וש or "
    "כש equal to one of the cue list. Draw: walk articles and sentences in order; take a sentence when its class "
    "(with or without cue) has no more taken than the other class (cue first on a tie), at most six per article, "
    "until the quota."
)

CUES = frozenset(
    "לא אין אינו אינה אינם אינן בלי אם אז או אבל אך אולם ואילו בתנאי אלא למרות וגם".split()
)
PREFIXES = ("וש", "כש", "ו", "ש")


class CollectionError(Exception):
    pass


# ---------------------------------------------------------------- pure parts

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def article_order(titles: list[str]) -> list[int]:
    """Indexes of the eligible titles, in order of the SHA-256 of the title (ties by index)."""
    eligible = [i for i, t in enumerate(titles) if not t.startswith(SKIP_PREFIX) and SKIP_PART not in t]
    return sorted(eligible, key=lambda i: (sha256(titles[i].encode("utf-8")), i))


def extract_lead(text: str) -> str:
    """The paragraphs before the first paragraph that holds a single line break or is a heading (one segment of
    kind `heading` by the segmenter's rule), joined by a blank line."""
    lead = []
    for paragraph in text.split("\n\n"):
        paragraph = paragraph.strip("\n")
        if "\n" in paragraph:
            break
        if not paragraph.strip():
            continue
        cut = segment(paragraph.strip(), "text")
        if len(cut) == 1 and cut[0].kind == "heading":
            break
        lead.append(paragraph.strip())
    return "\n\n".join(lead)


def lead_sentences(lead: str) -> list[dict]:
    """Sentences of kind `sentence` with 4 to 40 words and no trace of dropped text, each with the up to two
    sentences before it in the lead (every sentence as cut)."""
    cut = [lead[s.start:s.end] for s in segment(lead, "text") if s.kind == "sentence"]
    return [
        {"text": text, "context": cut[max(0, i - 2):i]}
        for i, text in enumerate(cut)
        if MIN_WORDS <= len(text.split()) <= MAX_WORDS and not GAP.search(text)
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

def collect(rows: list[dict], quota: int, sources_dir: Path, sentences_path: Path,
            source: dict = SOURCE) -> dict:
    """Draw from rows with `id`, `url`, `title` and `text`; store each contributing article's text unchanged."""
    sources_dir.mkdir(parents=True, exist_ok=True)
    drawer = Drawer(quota)
    drawn: list[dict] = []
    articles: list[dict] = []
    examined = 0
    for index in article_order([r["title"] for r in rows]):
        if drawer.done:
            break
        examined += 1
        row = rows[index]
        taken = drawer.take(lead_sentences(extract_lead(row["text"])))
        if not taken:
            continue
        name = f"{len(articles) + 1:03d}.txt"
        data = row["text"].encode("utf-8")
        (sources_dir / name).write_bytes(data)
        for item in taken:
            drawn.append({
                "id": f"w{len(drawn) + 1:03d}", "origin": "wikipedia", "article": row["title"],
                "page_id": int(row["id"]), "has_cue": item["has_cue"], "context": item["context"],
                "text": item["text"],
            })
        articles.append({"title": row["title"], "page_id": int(row["id"]), "url": row["url"], "file": name,
                         "sha256": sha256(data), "sentences_taken": len(taken)})

    manifest = {"rule": RULE, "source": source, "quota": quota, "articles_examined": examined,
                "articles": articles}
    (sources_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_sentences(sentences_path, drawn)
    if not drawer.done:
        raise CollectionError(f"quota not met: {len(drawn)} of {quota} sentences from {len(articles)} articles")
    return manifest


def read_rows(parquet: Path, expected_sha256: str) -> list[dict]:
    digest = hashlib.sha256()
    with parquet.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != expected_sha256:
        raise CollectionError(f"{parquet} does not have the recorded SHA-256 {expected_sha256}")
    import pyarrow.parquet as pq

    return pq.read_table(parquet, columns=["id", "url", "title", "text"]).to_pylist()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--parquet", type=Path, help="a local copy of the source file")
    parser.add_argument("--quota", type=int, default=DEFAULT_QUOTA)
    parser.add_argument("--sources-dir", type=Path, default=ROOT / "eval" / "formal" / "sources")
    parser.add_argument("--sentences", type=Path, default=ROOT / "eval" / "formal" / "sentences.jsonl")
    args = parser.parse_args(argv)
    try:
        if args.parquet is None:
            with tempfile.TemporaryDirectory() as folder:
                local = Path(folder) / "source.parquet"
                with urllib.request.urlopen(URL, timeout=600) as response, local.open("wb") as out:
                    shutil.copyfileobj(response, out)
                rows = read_rows(local, SOURCE["sha256"])
        else:
            rows = read_rows(args.parquet, SOURCE["sha256"])
        manifest = collect(rows, args.quota, args.sources_dir, args.sentences)
    except (CollectionError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"{sum(a['sentences_taken'] for a in manifest['articles'])} sentences from "
          f"{len(manifest['articles'])} articles ({manifest['articles_examined']} examined)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
