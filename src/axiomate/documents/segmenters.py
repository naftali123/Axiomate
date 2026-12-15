"""Segmenters by language: (version, function(text, format)). A language without an entry cannot be ingested."""
from __future__ import annotations

from typing import Callable

from axiomate.documents import segment, segment_he
from axiomate.documents.segment import Segment

SEGMENTERS: dict[str, tuple[str, Callable[[str, str], list[Segment]]]] = {
    "en": (segment.SEGMENTER_VERSION, segment.segment),
    "he": (segment_he.SEGMENTER_VERSION, segment_he.segment),
}
