"""Background reading of uploads (SC-5.15): a 20-file pack all read, a restart loses nothing, erasure removes
waiting files. SYNTHETIC one-page PDFs generated in the test."""

import os
import tempfile
from pathlib import Path

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

from conftest import session_headers, write_text_pdf
from fastapi.testclient import TestClient
from sqlalchemy import select

from pce import jobs
from pce.api import SessionFactory, app, run_job
from pce.db import Document, UploadJob, data_dir

client = TestClient(app)
SENIOR = session_headers("job-firm", "job.senior", "senior")
OTHER = session_headers("job-other", "job.other", "senior")


def new_prospect(code: str) -> int:
    r = client.post(
        "/api/prospects", headers=SENIOR, json={"code": code, "label": "SYNTHETIC", "domicile": "CH"}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def pdfs(tmp: Path, n: int) -> list[tuple[str, bytes]]:
    out = []
    for i in range(n):
        f = tmp / f"s{i}.pdf"
        write_text_pdf(
            f, [(72, 742, 14, "SYNTHETIC DEMO STATEMENT"), (72, 702, 12, f"Custody fee CHF {100 + i}.00")]
        )
        out.append((f.name, f.read_bytes()))
    return out


def upload(pid: int, files: list[tuple[str, bytes]]) -> list[dict]:
    r = client.post(
        f"/api/prospects/{pid}/documents",
        headers=SENIOR,
        files=[("files", (n, b, "application/pdf")) for n, b in files],
        data={"background": "true"},
    )
    assert r.status_code == 200, r.text
    return r.json()["results"]


def test_pack_of_20_returns_at_once_and_every_file_is_read(tmp_path):
    pid = new_prospect("JOB-1")
    pack = [*pdfs(tmp_path, 19), ("notes.pdf", b"not a pdf at all")]
    res = upload(pid, pack)
    assert [r["status"] for r in res] == ["queued"] * 20
    jobs.drain()
    status = {j["filename"]: j for j in client.get(f"/api/prospects/{pid}/jobs", headers=SENIOR).json()}
    assert len(status) == 20
    assert all(status[n]["status"] == "done" and status[n]["document_id"] for n, _ in pack[:19])
    assert status["notes.pdf"]["status"] == "rejected" and "not a PDF" in status["notes.pdf"]["error"]
    with SessionFactory() as db:
        assert len(db.scalars(select(Document).where(Document.prospect_id == pid)).all()) == 19
    assert not list((data_dir() / "storage" / "job-firm" / "incoming").iterdir())  # waiting bytes cleaned up
    assert client.get(f"/api/prospects/{pid}/jobs", headers=OTHER).status_code == 404


def test_restart_mid_run_loses_no_document(tmp_path):
    """Jobs a stopped server left queued or running are read again on start."""
    pid = new_prospect("JOB-2")
    incoming = data_dir() / "storage" / "job-firm" / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    with SessionFactory() as db:
        for i, (name, data) in enumerate(pdfs(tmp_path, 3)):
            path = incoming / f"restart-{i}"
            path.write_bytes(data)
            status = "running" if i == 0 else "queued"  # the server died while reading the first one
            db.add(
                UploadJob(
                    tenant_id="job-firm",
                    prospect_id=pid,
                    filename=name,
                    path=str(path),
                    status=status,
                    created_by="job.senior",
                    role="senior",
                )
            )
        db.commit()
        assert jobs.resume(db, run_job) >= 3
    jobs.drain()
    done = [j["status"] for j in client.get(f"/api/prospects/{pid}/jobs", headers=SENIOR).json()]
    assert done == ["done", "done", "done"]


def test_erasure_removes_waiting_jobs_and_their_bytes(tmp_path):
    pid = new_prospect("JOB-3")
    path = data_dir() / "storage" / "job-firm" / "incoming" / "waiting"
    path.write_bytes(pdfs(tmp_path, 1)[0][1])
    with SessionFactory() as db:
        db.add(
            UploadJob(
                tenant_id="job-firm",
                prospect_id=pid,
                filename="client.pdf",
                path=str(path),
                created_by="job.senior",
                role="senior",
            )
        )
        db.commit()
    r = client.delete(
        f"/api/prospects/{pid}", headers=SENIOR, params={"confirm": "JOB-3", "reason": "prospect_request"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["upload_jobs"] == 1 and not path.exists()
    with SessionFactory() as db:
        assert db.scalars(select(UploadJob).where(UploadJob.prospect_id == pid)).all() == []
