"""Parallel OCR reads the same pages as sequential reading; its pool follows the real CPU quota (SC-5.11)."""

from __future__ import annotations

import io
import shutil
from pathlib import Path

import pypdfium2
import pytest

from pce.demo import generate
from pce.extraction import layout


def _snapshot(pages: list[layout.PageInfo]) -> list:
    return [
        (
            p.number,
            p.width,
            p.height,
            p.engine,
            [(ln.engine, ln.confidence, [(c.text, c.bbox) for c in ln.cells]) for ln in p.lines],
        )
        for p in pages
    ]


@pytest.fixture(scope="module")
def synthetic_scan(tmp_path_factory: pytest.TempPathFactory) -> bytes:
    """A 4-page image-only PDF rasterised from the SYNTHETIC demo documents."""
    out = tmp_path_factory.mktemp("demo")
    images = []
    for path in sorted(p for p in generate.generate(out) if p.suffix == ".pdf" and "scan" not in p.name)[:4]:
        pdf = pypdfium2.PdfDocument(str(path))
        images.append(pdf[0].render(scale=200 / 72).to_pil().convert("L"))
        pdf.close()
    buf = io.BytesIO()
    images[0].save(buf, "PDF", resolution=200.0, save_all=True, append_images=images[1:])
    return buf.getvalue()


@pytest.mark.ocr
@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract binary not installed")
def test_parallel_ocr_matches_sequential(synthetic_scan: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PCE_OCR_WORKERS", "1")
    sequential = layout.read_pdf(synthetic_scan)
    monkeypatch.setenv("PCE_OCR_WORKERS", "4")
    parallel = layout.read_pdf(synthetic_scan)
    assert [p.engine for p in parallel] == [layout.ocr_engine()] * 4
    assert _snapshot(parallel) == _snapshot(sequential)


@pytest.fixture(autouse=True)
def _no_host_cgroup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Worker counts must not depend on the cgroup files of the machine running the tests."""
    monkeypatch.setattr(layout, "CGROUP_V1_QUOTA", tmp_path / "missing-quota")
    monkeypatch.setattr(layout, "CGROUP_MEMORY", (tmp_path / "missing-memory",))


@pytest.mark.parametrize(
    ("env", "cpu_max", "affinity", "expected"),
    [
        ("3", None, 8, 3),  # operator override wins
        ("0", None, 8, 1),  # never below one
        (None, "15000 100000", 8, 1),  # Render free: 0.15 CPU
        (None, "250000 100000", 8, 2),  # 2.5 CPUs
        (None, "max 100000", 2, 2),  # no quota: CPUs we may run on
        (None, None, 16, 4),  # capped: Tesseract per page is memory-heavy
    ],
)
def test_ocr_workers(
    env: str | None,
    cpu_max: str | None,
    affinity: int,
    expected: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if env is None:
        monkeypatch.delenv("PCE_OCR_WORKERS", raising=False)
    else:
        monkeypatch.setenv("PCE_OCR_WORKERS", env)
    quota = tmp_path / "cpu.max"
    if cpu_max is not None:
        quota.write_text(cpu_max + "\n")
    monkeypatch.setattr(layout, "CGROUP_CPU_MAX", quota)
    monkeypatch.setattr(layout.os, "sched_getaffinity", lambda _pid: set(range(affinity)), raising=False)
    assert layout.ocr_workers() == expected


def test_ocr_workers_without_affinity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """macOS has no ``os.sched_getaffinity``; the host CPU count is the allowance, still capped."""
    monkeypatch.delenv("PCE_OCR_WORKERS", raising=False)
    monkeypatch.delattr(layout.os, "sched_getaffinity", raising=False)
    monkeypatch.setattr(layout.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(layout, "CGROUP_CPU_MAX", tmp_path / "missing-cpu.max")
    assert layout.ocr_workers() == 4


@pytest.mark.parametrize(
    ("quota_us", "memory", "expected"),
    [
        ("15000", None, 1),  # cgroup v1 host, 0.15 CPU: was 8 workers and an out-of-memory kill on a scan
        ("-1", "536870912", 1),  # 512 MB (Render free), no CPU quota: one document at a time
        ("-1", "1073741824", 1),  # 1 GB: room for RapidOCR, one document at a time (SC-5.26)
        ("-1", "2147483648", 2),  # 2 GB
        ("-1", "9223372036854771712", 4),  # v1 "no limit" is a huge number, not a limit
        ("-1", "max", 4),  # v2 "no limit"
    ],
)
def test_ocr_workers_respect_v1_quota_and_memory(
    quota_us: str, memory: str | None, expected: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PCE_OCR_WORKERS", raising=False)
    monkeypatch.setattr(layout.os, "sched_getaffinity", lambda _pid: set(range(8)), raising=False)
    monkeypatch.setattr(layout, "CGROUP_CPU_MAX", tmp_path / "missing-cpu.max")
    (tmp_path / "quota").write_text(quota_us + "\n")
    (tmp_path / "period").write_text("100000\n")
    monkeypatch.setattr(layout, "CGROUP_V1_QUOTA", tmp_path / "quota")
    monkeypatch.setattr(layout, "CGROUP_V1_PERIOD", tmp_path / "period")
    mem = tmp_path / "memory"
    if memory is not None:
        mem.write_text(memory + "\n")
    monkeypatch.setattr(layout, "CGROUP_MEMORY", (mem,))
    assert layout.ocr_workers() == expected


def test_upload_route_runs_off_the_event_loop() -> None:
    """Reading a scan takes seconds to minutes; an ``async def`` route would freeze every other request."""
    import inspect

    from pce import api

    assert not inspect.iscoroutinefunction(api.upload)


@pytest.mark.parametrize(
    ("env", "memory", "expected"),
    [
        (None, None, "rapidocr"),  # no limit: the better reader
        (None, "536870912", "tesseract-ocr"),  # 512 MB: RapidOCR would be OOM-killed on a scan (SC-5.26)
        (None, "1073741824", "rapidocr"),  # 1 GB
        ("tesseract-ocr", None, "tesseract-ocr"),  # operator override wins
        ("rapidocr", "536870912", "rapidocr"),
        ("nonsense", None, "rapidocr"),  # an unknown name is ignored
    ],
)
def test_ocr_engine_fits_the_memory_limit(
    env: str | None, memory: str | None, expected: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("rapidocr")
    if env is None:
        monkeypatch.delenv("PCE_OCR_ENGINE", raising=False)
    else:
        monkeypatch.setenv("PCE_OCR_ENGINE", env)
    mem = tmp_path / "memory"
    if memory is not None:
        mem.write_text(memory + "\n")
    monkeypatch.setattr(layout, "CGROUP_MEMORY", (mem,))
    assert layout.ocr_engine() == expected
