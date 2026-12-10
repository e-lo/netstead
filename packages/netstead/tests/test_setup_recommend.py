"""Model recommendation from RAM and GPU, against the packaged catalog."""

from __future__ import annotations

from dataclasses import replace

import pytest
from netstead.llm.catalog import Catalog, load_catalog
from netstead.setup.probe import OllamaState, Probe
from netstead.setup.recommend import recommend

BASE = Probe(
    os="linux",
    arch="x86_64",
    ram_gb=16.0,
    gpu=None,
    gpu_vram_gb=None,
    disk_free_gb=100.0,
    ollama=OllamaState(installed=True, running=True, models=(), base_url="http://localhost:11434", error=None),
    keyring=True,
    container=None,
    exposed=False,
)


def machine(ram: float | None, vram: float | None = None, gpu: str | None = None) -> Probe:
    return replace(BASE, ram_gb=ram, gpu_vram_gb=vram, gpu=gpu or ("nvidia" if vram else None))


@pytest.mark.parametrize(
    ("ram", "vram", "intent", "plan"),
    [
        (8, None, None, None),
        (16, None, "qwen3:4b", None),
        (32, None, "qwen3:14b", None),
        (16, 12, "qwen3:14b", None),
        (64, None, "qwen3:14b", "qwen3:32b"),
        (16, 24, "qwen3:14b", "qwen3:32b"),
        (None, None, None, None),
        (11, None, None, None),
        (12, None, "qwen3:4b", None),
        (23, None, "qwen3:4b", None),
        (24, None, "qwen3:14b", None),
        (47, None, "qwen3:14b", None),
        (48, None, "qwen3:14b", "qwen3:32b"),
        (8, 11, None, None),
        (8, 12, "qwen3:14b", None),
        (8, 24, "qwen3:14b", "qwen3:32b"),
    ],
)
def test_recommendation_table(ram: float | None, vram: float | None, intent: str | None, plan: str | None) -> None:
    rec = recommend(machine(ram, vram), load_catalog())
    assert (rec.intent.id if rec.intent else None, rec.plan.id if rec.plan else None) == (intent, plan)
    assert rec.reason


def test_unknown_memory_says_so() -> None:
    assert "memory" in recommend(machine(None), load_catalog()).reason


def test_apple_unified_memory_counts_as_ram_only() -> None:
    rec = recommend(machine(16, 16, gpu="apple"), load_catalog())
    assert rec.intent is not None and rec.intent.id == "qwen3:4b"
    assert rec.plan is None


def test_missing_catalog_model_is_skipped() -> None:
    full = load_catalog()
    ollama = full["ollama"]
    trimmed = replace(ollama, models=tuple(m for m in ollama.models if m.id != "qwen3:14b"))
    catalog = Catalog(providers={**full.providers, "ollama": trimmed})
    rec = recommend(machine(32), catalog)
    assert rec.intent is not None and rec.intent.id == "qwen3:4b"
    assert rec.intent in trimmed.models
    big = recommend(machine(64), catalog)
    assert big.intent is not None and big.intent.id == "qwen3:4b"
    assert big.plan is not None and big.plan.id == "qwen3:32b"


def test_catalog_without_ollama_recommends_nothing() -> None:
    full = load_catalog()
    catalog = Catalog(providers={k: v for k, v in full.providers.items() if k != "ollama"})
    rec = recommend(machine(64), catalog)
    assert (rec.intent, rec.plan) == (None, None)
    assert "Ollama" in rec.reason
