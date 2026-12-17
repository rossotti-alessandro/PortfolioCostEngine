"""SC-21.2: any provider's answers on public pages are stored and become factory steps; imports work."""

import json
from pathlib import Path

import pytest

from pce.ai import providers
from pce.evaluation.factory import model_run, steps
from pce.evaluation.factory.corpus import Unit
from pce.evaluation.factory.steps import Pipeline


def _unit(tmp_path: Path, page: str, condition: str = "digital") -> Unit:
    pdf = tmp_path / f"{page}.pdf"
    pdf.write_bytes(b"%PDF SYNTHETIC")
    return Unit(page, "doc.pdf", "kid_priips", "en", condition, pdf)


class FakeProvider(providers.Provider):
    def complete(self, prompt, images=(), system="", max_tokens=1024, step="llm"):
        self.calls = getattr(self, "calls", 0) + 1
        text = "Ongoing costs, % | 1.20%\nEntry costs | 0\nEND\nignored | 9"
        return providers.Completion(text, self.model, 100, 10, 0.1)


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    api, local = tmp_path / "api", tmp_path / "local"
    monkeypatch.setattr(model_run, "API_DIR", api)
    monkeypatch.setattr(model_run, "LOCAL_DIR", local)
    monkeypatch.setattr(steps, "API_DIR", api)
    monkeypatch.setattr(model_run, "page_png", lambda pdf: b"png")
    return api, local


def test_hosted_answers_go_to_api_folder_once(tmp_path, dirs):
    api, _ = dirs
    p = FakeProvider("anthropic", "claude-fable-5-2", "", "k")
    units = [_unit(tmp_path, "g-a-p1"), _unit(tmp_path, "g-b-p1")]
    assert model_run.run(p, units, model_run.store_dir(p)) == 2
    assert model_run.run(p, units, model_run.store_dir(p)) == 0  # stored answers are reused
    rec = json.loads((api / "claude-fable-5-2" / "g-a-p1@digital.json").read_text())
    assert rec["answers"] == [
        {"label": "Ongoing costs, %", "value": "1.20%"},
        {"label": "Entry costs", "value": "0"},
    ]
    assert steps._model_answers("api:claude-fable-5-2", units[0]) == rec["answers"]


def test_local_server_answers_go_to_local_folder(dirs):
    _, local = dirs
    p = FakeProvider("openai", "qwen3-vl-4b", "http://127.0.0.1:8091/v1", "")
    assert model_run.store_dir(p) == local / "qwen3-vl-4b"


def test_import_lab_answers_for_digital_copies_only(tmp_path, dirs):
    api, _ = dirs
    src = tmp_path / "fable52_answers.json"
    src.write_text(json.dumps({"g-a-p1": [{"label": "Custody fee", "value": "0.25%"}]}))
    units = [_unit(tmp_path, "g-a-p1"), _unit(tmp_path, "g-a-p1", "photo"), _unit(tmp_path, "g-z-p1")]
    assert model_run.import_answers(src, "claude-fable-5-2", units, api) == 1
    assert not (api / "claude-fable-5-2" / "g-a-p1@photo.json").exists()


def test_api_step_refused_without_stored_answer(tmp_path, dirs):
    u = _unit(tmp_path, "g-a-p1")
    assert (
        steps.valid(Pipeline("text", "api:claude-opus-5-5", "rules"), u)
        == "no stored model answer for this unit"
    )
    assert "itself" in steps.valid(Pipeline("text", "api:m", "rules", "api:m-agree"), u)
