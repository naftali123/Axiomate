"""Draft the sentence-boundary labels of the Wikipedia leads for the owner to confirm (spec 005, task T008).

Writes `eval/formal/boundaries/draft.json` (once confirmed, kept as `labels.json`) (the segments the Hebrew segmenter cuts in each lead, with offsets into
the lead) and `eval/formal/boundaries/review.md` (the same, one segment per line, in Hebrew, for review). Because the
draft comes from the rules being measured, the review lists first every place where an independent naive rule (a
sentence ends at `.`, `!` or `?` followed by whitespace) disagrees with them, so that those are looked at, not
passed over.

Usage: python tools/boundary_review.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from axiomate.documents.segment_he import SEGMENTER_VERSION, segment  # noqa: E402
from collect_wikipedia import extract_lead, sha256  # noqa: E402

SOURCES = ROOT / "eval" / "formal" / "sources"
OUT = ROOT / "eval" / "formal" / "boundaries"
_NAIVE = re.compile(r"[.!?]+(?=\s)")
_KINDS = {"heading": "כותרת", "table_row": "שורת טבלה"}


def disagreements(lead: str, ends: set[int]) -> list[tuple[int, str]]:
    """Offsets where exactly one of the rules and the naive rule ends a sentence, inside a paragraph."""
    naive = {m.end() for m in _NAIVE.finditer(lead)}
    found = []
    for offset in sorted(ends ^ naive):
        if offset >= len(lead) or lead[offset:offset + 2] == "\n\n":
            continue
        found.append((offset, "הכללים חותכים כאן" if offset in ends else "הכללים לא חותכים כאן"))
    return found


def main() -> int:
    manifest = json.loads((SOURCES / "manifest.json").read_text(encoding="utf-8"))
    draft = {"segmenter_version": SEGMENTER_VERSION, "drafted_by": "segmenter", "confirmed_by": None,
             "confirmed_on": None, "articles": []}
    points, body = [], []
    for number, article in enumerate(manifest["articles"], 1):
        lead = extract_lead((SOURCES / article["file"]).read_text(encoding="utf-8"))
        segments = segment(lead, "text")
        draft["articles"].append({
            "page_id": article["page_id"], "title": article["title"], "file": article["file"],
            "lead_sha256": sha256(lead.encode("utf-8")),
            "segments": [[s.start, s.end, s.kind] for s in segments]})
        body.append(f"### {number}. {article['title']}\n")
        for index, s in enumerate(segments, 1):
            kind = f" ({_KINDS[s.kind]})" if s.kind in _KINDS else ""
            body.append(f"{number}.{index}{kind}: {lead[s.start:s.end]}  ")
        body.append("")
        for offset, what in disagreements(lead, {s.end for s in segments}):
            index = next(i for i, s in enumerate(segments, 1) if s.start <= offset <= s.end)
            before, after = lead[max(0, offset - 60):offset], lead[offset:offset + 60]
            points.append(f"- **{number}.{index}** ({article['title']}) – {what}: …{before} ‖ {after}…")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "draft.json").write_text(json.dumps(draft, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    total = sum(len(a["segments"]) for a in draft["articles"])
    review = [
        "# סקירת גבולות משפטים – פסקאות הפתיחה מוויקיפדיה (מפרט 005, T008)",
        "",
        f"{len(draft['articles'])} ערכים, {total} קטעים. כל שורה היא קטע אחד כפי שכללי החלוקה בעברית חתכו "
        "אותו. מספר הקטע הוא «ערך.קטע».",
        "",
        "**איך מאשרים:** עבור על הרשימה וכתוב רק את התיקונים, למשל «12.3 צריך להתפצל אחרי \"...\"» או "
        "«40.2 ו־40.3 הם משפט אחד». כל קטע שלא הזכרת נחשב מאושר. ההחלטות הן לפי איך שקורא אנושי היה "
        "מחלק, לא לפי הכללים.",
        "",
        f"## מקומות שבהם כלל פשוט חולק על הכללים ({len(points)})",
        "",
        "הכלל הפשוט: נקודה, סימן שאלה או קריאה ואחריהם רווח מסיימים משפט. ‖ מסמן את המקום. "
        "כדאי לבדוק את אלה קודם.",
        "",
        *points,
        "",
        "## כל הקטעים",
        "",
        *body,
    ]
    (OUT / "review.md").write_text("\n".join(review) + "\n", encoding="utf-8")
    print(f"{total} segments in {len(draft['articles'])} leads; {len(points)} points of disagreement")
    return 0


if __name__ == "__main__":
    sys.exit(main())
