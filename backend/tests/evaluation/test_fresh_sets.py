"""A fresh page set is only fresh when none of its documents was labelled in an earlier set."""

import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[3] / "data"
# h5 and h5b were drafted in parallel and share one document; both are used up and now in tuning.
SHARED = {"h5", "h5b"}
FRESH = sorted(p for p in (DATA / "gold" / "fresh").glob("*/pages.json") if p.parent.name not in SHARED)


def _pages(path: Path) -> list[dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return raw if isinstance(raw, list) else raw["pages"]


def _document(page: dict) -> set[str]:
    url = (page.get("url") or "").split("//")[-1].split("?")[0].lower()
    return {key for key in (page.get("sha256"), url) if key}


@pytest.mark.parametrize("path", FRESH, ids=lambda p: p.parent.name)
def test_no_document_was_labelled_in_another_set(path: Path) -> None:
    """A set that joined tuning keeps its page ids, so its own copies there do not count."""
    own = _pages(path)
    ids = {page["id"] for page in own}
    others = [
        page
        for other in [*DATA.glob("gold/**/pages.json"), DATA / "specimens/ocrbench/pages.json"]
        if other != path
        for page in _pages(other)
        if page["id"] not in ids
    ]
    seen = set().union(*(_document(page) for page in others))
    assert not sorted({page["file"] for page in own if _document(page) & seen})
