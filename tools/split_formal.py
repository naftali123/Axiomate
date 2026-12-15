"""Development / held-out split of the formal evaluation sentences (spec 005, plan decision 14).

Reads eval/formal/sentences.jsonl and eval/formal/sources/manifest.json and writes
eval/formal/splits.json. Standard library only.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SENTENCES = ROOT / "eval" / "formal" / "sentences.jsonl"
MANIFEST = ROOT / "eval" / "formal" / "sources" / "manifest.json"
OUTPUT = ROOT / "eval" / "formal" / "splits.json"

RULE = (
    "Every third constructed sentence (the 3rd, 6th, 9th, ... in file order) and every third "
    "Wikipedia article (the 3rd, 6th, 9th, ... in manifest order, with all its sentences) goes to "
    "held-out; the rest go to development."
)


def split(sentences: list[dict], articles: list[dict]) -> dict:
    """Return the split as a dict with the rule, sentence ids and article page ids per side."""
    held_pages = {article["page_id"] for position, article in enumerate(articles, 1) if position % 3 == 0}
    dev_pages = [article["page_id"] for article in articles if article["page_id"] not in held_pages]
    held_pages_in_order = [article["page_id"] for article in articles if article["page_id"] in held_pages]

    development, held_out = [], []
    constructed_position = 0
    for sentence in sentences:
        if sentence["origin"] == "constructed":
            constructed_position += 1
            is_held = constructed_position % 3 == 0
        else:
            is_held = sentence["page_id"] in held_pages
        (held_out if is_held else development).append(sentence["id"])

    return {
        "rule": RULE,
        "development": {"sentences": development, "articles": dev_pages},
        "held_out": {"sentences": held_out, "articles": held_pages_in_order},
    }


def main() -> None:
    sentences = [json.loads(line) for line in SENTENCES.read_text(encoding="utf-8").splitlines() if line.strip()]
    articles = json.loads(MANIFEST.read_text(encoding="utf-8"))["articles"]
    OUTPUT.write_text(json.dumps(split(sentences, articles), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
