"""Machine probe: memory, GPU, disk, Ollama, keyring, container and bind, for the setup wizard.

Read-only. Nothing here installs anything or talks to a non-local host; the only network call is
the registry's own (timeout-bounded) listing of the local Ollama's models.
"""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from netstead.llm.errors import LLMError, ProviderTimeout, RemoteNotAllowed

if TYPE_CHECKING:
    from netstead.config import Settings
    from netstead.llm.registry import ProviderRegistry

__all__ = ["OllamaState", "Probe", "container_kind", "gpu", "ollama_installed", "ollama_models_dir", "probe", "ram_gb"]

_GIB = 1024**3
_SUBPROCESS_TIMEOUT_S = 2.0


@dataclass(frozen=True)
class OllamaState:
    """Whether Ollama is on this machine, answering, and which models it holds."""

    installed: bool
    running: bool
    models: tuple[str, ...]
    base_url: str
    error: str | None

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe form."""
        return {**asdict(self), "models": list(self.models)}


@dataclass(frozen=True)
class Probe:
    """What the wizard knows about this machine. ``None`` means "could not tell"."""

    os: str
    arch: str
    ram_gb: float | None
    gpu: str | None
    gpu_vram_gb: float | None
    disk_free_gb: float | None
    ollama: OllamaState
    keyring: bool
    container: Literal["podman", "docker"] | None
    exposed: bool

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe form."""
        return {**asdict(self), "ollama": self.ollama.to_dict()}


def _run(cmd: list[str]) -> str | None:
    """Stdout of ``cmd`` (stripped), or ``None`` when it is missing, fails or takes over 2 s."""
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=_SUBPROCESS_TIMEOUT_S, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() or None


def _ram_bytes_windows() -> int | None:
    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = MemoryStatus()
    status.dwLength = ctypes.sizeof(MemoryStatus)
    try:
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
            return None
    except (AttributeError, OSError):
        return None
    return int(status.ullTotalPhys)


def _ram_bytes_posix() -> int | None:
    if sys.platform == "darwin":
        out = _run(["sysctl", "-n", "hw.memsize"])
        return int(out) if out and out.isdigit() else None
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):
        return None


def ram_gb() -> float | None:
    """Installed memory in GiB, or ``None`` when no platform reader works."""
    total = _ram_bytes_windows() if sys.platform == "win32" else _ram_bytes_posix()
    return round(total / _GIB, 1) if total else None


def gpu() -> tuple[str | None, float | None]:
    """``(name, vram_gb)``: Apple Silicon reports unified memory; else the first NVIDIA GPU; else ``(None, None)``."""
    if sys.platform == "darwin" and platform.machine() == "arm64":
        return "apple", ram_gb()
    out = _run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"])
    if not out:
        return None, None
    name, _, memory = out.splitlines()[0].partition(",")
    mib = memory.strip().removesuffix("MiB").strip()
    return name.strip() or None, round(int(mib) / 1024, 1) if mib.isdigit() else None


def _ollama_paths() -> list[Path]:
    paths = [Path("/Applications/Ollama.app"), Path("/usr/local/bin/ollama"), Path("/usr/bin/ollama")]
    if local := os.environ.get("LOCALAPPDATA"):
        paths.append(Path(local) / "Programs" / "Ollama" / "ollama.exe")
    return paths


def ollama_installed() -> bool:
    """Whether an Ollama executable or app is on this machine (on ``PATH`` or in its standard place)."""
    return shutil.which("ollama") is not None or any(p.exists() for p in _ollama_paths())


def ollama_models_dir() -> Path:
    """Where Ollama keeps models: ``OLLAMA_MODELS``, else ``~/.ollama/models``."""
    override = os.environ.get("OLLAMA_MODELS")
    return Path(override).expanduser() if override else Path.home() / ".ollama" / "models"


def container_kind(root: Path = Path("/")) -> Literal["podman", "docker"] | None:
    """The container runtime this process runs inside (from its marker files under ``root``), or ``None``."""
    if (root / "run" / ".containerenv").exists():
        return "podman"
    if (root / ".dockerenv").exists():
        return "docker"
    return None


def _disk_free_gb(path: Path) -> float | None:
    """Free GiB on the volume holding ``path`` (its nearest existing parent)."""
    target = path
    while not target.exists() and target != target.parent:
        target = target.parent
    try:
        return round(shutil.disk_usage(target).free / _GIB, 1)
    except OSError:
        return None


def _ollama_state(registry: ProviderRegistry) -> OllamaState:
    base_url = registry.base_url("ollama")
    installed = ollama_installed()
    try:
        models = tuple(str(m["id"]) for m in registry.models("ollama"))
    except ProviderTimeout:
        return OllamaState(installed, False, (), base_url, "timed out")
    except (RemoteNotAllowed, LLMError) as exc:
        return OllamaState(installed, False, (), base_url, str(exc))
    return OllamaState(installed, True, models, base_url, None)


def probe(settings: Settings, registry: ProviderRegistry) -> Probe:
    """Look at this machine. Never raises for an unreadable fact; it reports ``None`` for it."""
    from netstead.workbench.server import is_loopback_host  # deferred: keep the workbench out of setup's import path

    gpu_name, vram = gpu()
    return Probe(
        os=platform.system().lower(),
        arch=platform.machine().lower(),
        ram_gb=ram_gb(),
        gpu=gpu_name,
        gpu_vram_gb=vram,
        disk_free_gb=_disk_free_gb(ollama_models_dir()),
        ollama=_ollama_state(registry),
        keyring=registry.secrets.keyring_available,
        container=container_kind(),
        exposed=not is_loopback_host(settings.app.host),
    )
