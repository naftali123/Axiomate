"""Only the store's write paths insert rows (constitution: an append-only store; spec 002 plan decision 14)."""

import pathlib
import re

import axiomate

INSERT_RE = re.compile(r"\bINSERT\s+(OR\s+\w+\s+)?INTO\b", re.IGNORECASE)
PACKAGE_DIR = pathlib.Path(axiomate.__file__).parent
ALLOWED = {
    "documents/ingest.py",
    "claims/submit.py",
    "store/db.py",
    "store/runs.py",
}


def _insert_files() -> set[str]:
    found = set()
    for path in PACKAGE_DIR.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        if INSERT_RE.search(path.read_text(encoding="utf-8")):
            found.add(path.relative_to(PACKAGE_DIR).as_posix())
    return found


def test_only_write_paths_insert_rows():
    found = _insert_files()
    extra = sorted(found - ALLOWED)
    assert found <= ALLOWED, f"unexpected files contain INSERT INTO: {extra}"


def test_check_is_not_vacuous():
    found = _insert_files()
    assert {"claims/submit.py", "store/runs.py"} <= found
