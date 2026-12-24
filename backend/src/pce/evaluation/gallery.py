"""Build the browsable gold set: page picture, labelled figures, and what the app read (SC-17.38).

    cd backend
    uv run python -m pce.evaluation.gallery --out DIR [--fees DIR] [--holdings FILE] [--sets gold,h10,...]

``--fees`` is the output folder of ``pce.evaluation.trust collect``; ``--holdings`` the file written by
``pce.evaluation.holdings --out``. DIR gets ``index.html``, ``pages.json`` (one page per line) and the
pictures in packs of twelve, few enough files to publish as one private page.
Public documents only: the page sets hold nothing else.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
from pathlib import Path

import numpy as np

from ..extraction import layout, trust
from ..extraction.models import Fact
from .factory import corpus, methods
from .holdings import Holding
from .holdings import load as load_holdings
from .holdings import match as match_holdings
from .metrics import words
from .trust import judge

SETS = "gold,h10,h11,h12,h13,h14,h15,h16,h17,s1"
SURE = 0.9
WIDTH = 1000  # pixels: small print stays legible and a page stays near 100 kB
PACK = 12  # pictures per file: about 1 MB, loaded when a page of the pack is opened
SAMPLE = 10  # one page in ten is the fixed spot-check sample


def _box(bbox: list[float] | None, size: tuple[float, float]) -> list[float] | None:
    """Percent of the page, so the browser can place it on a picture of any width."""
    if not bbox:
        return None
    x0, y0, x1, y1 = bbox
    w, h = size
    return [round(100 * v, 2) for v in (x0 / w, y0 / h, (x1 - x0) / w, (y1 - y0) / h)]


def _probabilities(facts: list[Fact]) -> list[float | None]:
    """p_right of every fee figure, in the order given."""
    asked = [f for f in facts if f.kind in trust.KINDS and f.review is not None]
    if not asked:
        return [None] * len(facts)
    m = trust._model()
    same_page = [f for f in facts if f.kind in trust.KINDS]
    raw = m["trees"].predict_proba(np.array([trust.features(f, same_page) for f in asked]))[:, 1]
    raw = np.clip(raw, 1e-4, 1 - 1e-4)
    p = iter(1 / (1 + np.exp(-(m["a"] * np.log(raw / (1 - raw)) + m["b"]))))
    return [float(next(p)) if f.kind in trust.KINDS and f.review is not None else None for f in facts]


def fee_items(gold: list, facts: list[dict], size: tuple[float, float]) -> list[dict]:
    """Labelled fees with their state (sure, check, missed), then figures the app read that are no fee."""
    verdicts = judge(gold, facts)
    p = _probabilities([Fact(**f) for f in facts])
    out, used = [], set()
    for g in gold:
        single = {
            i
            for i, f in enumerate(facts)
            if i not in used and verdicts[i] == "right" and judge([g], [f]) == ["right"]
        }
        i = max(single, key=lambda i: p[i] or 0, default=None)
        used.add(i)
        state = "missed" if i is None else "sure" if (p[i] or 0) >= SURE else "check"
        out.append({"k": "fee", "s": state, "l": g.label, "v": g.value, "b": _box(g.bbox, size)})
    for i, f in enumerate(facts):
        if verdicts[i] != "right":
            printed = f["extra"].get("printed") or f["value"]
            state = "extra-sure" if (p[i] or 0) >= SURE else "extra"
            box = _box(f["evidence"].get("bbox"), size)
            out.append({"k": "fee", "s": state, "l": f["label"][:120], "v": printed, "b": box})
    return out


def _find(row: Holding, lines: list[list[dict]], used: set[int]) -> list[float] | None:
    """The box of a holding's printed value (or quantity) on the line that carries most of its name."""
    want = (row.value or row.quantity).lstrip("-")
    plain = lambda t: re.sub(r"[^\d]", "", t)  # noqa: E731
    best = None
    for n, line in enumerate(lines):
        near = words(" ".join(w["text"] for m in lines[max(0, n - 1) : n + 2] for w in m))
        here = words(" ".join(w["text"] for w in line))
        for w in line:
            digits = plain(w["text"])
            if id(w) in used or not digits or digits.rstrip("0") != plain(want).rstrip("0"):
                continue
            rank = (len(words(row.name) & here), len(words(row.name) & near))
            if best is None or rank > best[0]:
                best = (rank, w)
    if best is None:
        return None
    w = best[1]
    used.add(id(w))
    return [w["x0"], w["top"], w["x1"], w["bottom"]]


def holding_items(rows: list[Holding], facts: list[dict], pdf: Path, size: tuple[float, float]) -> list[dict]:
    with layout.open_plumber(pdf.read_bytes()) as doc:
        lines: dict[int, list[dict]] = {}
        for w in doc.pages[0].extract_words():
            lines.setdefault(round(w["top"] / 3), []).append(w)
    used: set[int] = set()
    pairs = match_holdings(rows, facts)
    out = []
    for n, r in enumerate(rows):
        detail = " · ".join(f"{k} {v}" for k, v in (("quantità", r.quantity), ("prezzo", r.price)) if v)
        state = "none" if not r.value else "check" if n in pairs else "missed"
        box = _box(_find(r, [lines[k] for k in sorted(lines)], used), size)
        out.append({"k": "holding", "s": state, "l": r.name, "v": r.value or "-", "d": detail, "b": box})
    for i, f in enumerate(facts):
        if i not in pairs.values() and float(f["value"]):
            box = _box(f["evidence"].get("bbox"), size)
            out.append({"k": "holding", "s": "extra", "l": f["label"][:120], "v": f["value"], "b": box})
    return out


def _picture(pdf: Path) -> tuple[str, tuple[float, float]]:
    """The page as base64 WebP, and its size in points."""
    with layout.open_pdfium(pdf.read_bytes()) as doc:
        page = doc[0]
        size = page.get_size()
        target = io.BytesIO()
        page.render(scale=WIDTH / size[0]).to_pil().convert("RGB").save(target, "WEBP", quality=60)
    return base64.b64encode(target.getvalue()).decode(), size


def build(sets: list[str], fees: Path, holdings: Path | None, out: Path) -> list[dict]:
    held = {p.page_id: p for p in load_holdings()}
    read = json.loads(holdings.read_text()) if holdings else {}
    out.mkdir(parents=True, exist_ok=True)
    base, records = os.environ.get("PCE_FRESH_PDFS"), []
    pictures: list[tuple[str, str]] = []
    for name in sorted(sets, key=lambda s: s != "gold"):  # a fresh set redirects the loader
        if base:
            os.environ["PCE_FRESH_PDFS"] = str(Path(base) / name)
        units, _ = methods.page_set(name)
        about = {p["id"]: p for p in corpus._pages("gold")[0]}
        for u in units:
            path = fees / f"{u.page_id}.json"
            if not path.exists():
                continue
            picture, size = _picture(u.pdf)
            pictures.append((u.page_id, picture))
            items = fee_items(u.gold, json.loads(path.read_text())["facts"], size)
            page, extra = held.get(u.page_id), {}
            if page and u.page_id in read:
                got = read[u.page_id]
                items += holding_items(page.rows, got["facts"], u.pdf, size)
                extra = {"date": page.as_of, "ccy": page.currency, "readDate": got["profile"].get("as_of")}
            meta = about[u.page_id]
            record = {
                "id": u.page_id,
                "issuer": re.sub(r"\s*\(.*", "", meta["issuer"]),
                "family": u.family,
                "lang": u.language,
                "page": meta["page"],
                "url": meta.get("url"),
                "ratio": round(size[1] / size[0], 4),
                "sample": hashlib.sha256(u.page_id.encode()).digest()[0] % SAMPLE == 0,
                "items": items,
            }
            record["items"].sort(key=lambda i: i["s"].startswith("extra"))
            records.append(record | extra)
    if base:
        os.environ["PCE_FRESH_PDFS"] = base
    for n in range(0, len(pictures), PACK):
        (out / f"img-{n // PACK}.json").write_text(json.dumps(dict(pictures[n : n + PACK])), "utf-8")
    lines = ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in records)
    (out / "pages.json").write_text(f"[\n{lines}\n]\n", encoding="utf-8")
    (out / "index.html").write_text(Path(__file__).with_suffix(".html").read_text("utf-8"), "utf-8")
    return records


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--fees", type=Path, default=corpus.ROOT / "var" / "factory" / "trust")
    ap.add_argument("--holdings", type=Path)
    ap.add_argument("--sets", default=SETS)
    a = ap.parse_args()
    records = build(a.sets.split(","), a.fees, a.holdings, a.out)
    print(f"{len(records)} pages, {sum(len(r['items']) for r in records)} figures in {a.out}")


if __name__ == "__main__":
    main()
