"""IT and budget notes: filled from the probe and catalog, never holding a key."""

from __future__ import annotations

from dataclasses import replace

import pytest
from netstead.config import AssistantSettings
from netstead.llm.catalog import ModelInfo, load_catalog
from netstead.setup.notes import Usage, budget_note, it_note, monthly_estimate
from netstead.setup.probe import OllamaState, Probe

PROBE = Probe(
    os="darwin",
    arch="arm64",
    ram_gb=16.0,
    gpu=None,
    gpu_vram_gb=None,
    disk_free_gb=100.0,
    ollama=OllamaState(installed=False, running=False, models=(), base_url="http://localhost:11434", error=None),
    keyring=True,
    container=None,
    exposed=False,
)
SENDS = ["your utterance", "the selection tool's schema (GMNS field names such as lanes)"]


def test_monthly_estimate() -> None:
    haiku = load_catalog()["anthropic"].model("claude-haiku-5-5")
    assert haiku is not None
    assert monthly_estimate(haiku, Usage()) == pytest.approx(0.378)


def test_estimate_none_without_prices() -> None:
    assert monthly_estimate(ModelInfo(id="x", label="X"), Usage()) is None


def test_it_note_snapshot() -> None:
    model = load_catalog()["ollama"].model("qwen3:4b")
    note = it_note(PROBE, model)
    for expected in (
        "https://ollama.com/download/mac",
        "2.5 GB",
        "localhost:11434",
        "No data leaves this computer",
        "MIT",
    ):
        assert expected in note
    assert "To uninstall" in note
    assert "{" not in note
    assert "$" not in note


def test_it_note_without_model() -> None:
    note = it_note(replace(PROBE, os="windows"), None)
    assert "https://ollama.com/download/windows" in note
    assert "No model is recommended for this machine" in note
    assert " GB for" not in note


def test_budget_note_snapshot() -> None:
    provider = load_catalog()["anthropic"]
    model = provider.model("claude-haiku-5-5")
    assert model is not None
    note = budget_note(provider, model, Usage(), AssistantSettings(), SENDS)
    for expected in (
        provider.label,
        model.id,
        "40 requests per working day",
        "3000 input tokens",
        "300 output tokens",
        "About $0.38 a month",
        "above $1.00",
        "no monthly cap set",
        "your utterance",
        "selection tool's schema",
    ):
        assert expected in note
    if provider.prices_checked:
        assert f"Prices as of {provider.prices_checked}" in note
    assert "{" not in note
    assert "$$" not in note
    assert "$name" not in note


def test_budget_note_cap_and_missing_prices() -> None:
    provider = load_catalog()["anthropic"]
    bare = ModelInfo(id="x", label="X")
    note = budget_note(provider, bare, Usage(), AssistantSettings(monthly_cap_usd=20.0), SENDS)
    assert "no estimate: prices for this model are not in netstead's catalog" in note
    assert "$20.00 a month" in note
    assert "no monthly cap set" not in note


def test_notes_never_contain_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test123")
    catalog = load_catalog()
    provider = catalog["anthropic"]
    model = provider.model(provider.default_model)
    assert model is not None
    texts = [
        it_note(PROBE, catalog["ollama"].model("qwen3:4b")),
        budget_note(provider, model, Usage(), AssistantSettings(), SENDS),
    ]
    assert all("sk-ant-test123" not in t for t in texts)
