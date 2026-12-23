"""Paths, environment, providers and ffmpeg discovery for ChopScene v2."""
from __future__ import annotations

import glob
import os
import shutil
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("CHOPSCENE_DATA") or ROOT / "data")
JOBS = DATA / "jobs"
ASSETS = ROOT / "assets"
WEB = ROOT / "web"
ENV_FILE = ROOT / ".env"

JOBS.mkdir(parents=True, exist_ok=True)
load_dotenv(ENV_FILE)

# --------------------------------------------------------------------------- #
# ffmpeg
# --------------------------------------------------------------------------- #
_bins: dict[str, str] = {}


def find_binary(name: str) -> str:
    """Locate ffmpeg / ffprobe, including a fresh winget install that the
    current shell's PATH may not know about yet."""
    if name in _bins:
        return _bins[name]
    found = shutil.which(name)
    if not found:
        local = os.environ.get("LOCALAPPDATA")
        candidates: list[str] = []
        if local:
            candidates += glob.glob(
                os.path.join(local, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "**", f"{name}.exe"),
                recursive=True,
            )
            candidates.append(os.path.join(local, "Microsoft", "WinGet", "Links", f"{name}.exe"))
        candidates += [rf"C:\ffmpeg\bin\{name}.exe", rf"C:\Program Files\ffmpeg\bin\{name}.exe",
                       f"/usr/local/bin/{name}", f"/opt/homebrew/bin/{name}"]
        found = next((c for c in candidates if os.path.exists(c)), None)
    if not found:
        raise RuntimeError(f"{name} was not found. Install ffmpeg (winget install Gyan.FFmpeg) and restart.")
    _bins[name] = found
    # Whisper shells out to a bare "ffmpeg", so make sure it is on PATH.
    bindir = str(Path(found).parent)
    if bindir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = bindir + os.pathsep + os.environ.get("PATH", "")
    return found


def ffmpeg_ok() -> bool:
    try:
        find_binary("ffmpeg")
        find_binary("ffprobe")
        return True
    except RuntimeError:
        return False


def fonts_dir() -> str | None:
    """Folder libass should search for fonts (Windows ships them centrally)."""
    win = os.environ.get("WINDIR")
    if win and Path(win, "Fonts").exists():
        return str(Path(win, "Fonts")).replace("\\", "/")
    for p in ("/usr/share/fonts", "/Library/Fonts"):
        if Path(p).exists():
            return p
    return None


# --------------------------------------------------------------------------- #
# LLM providers (same .env variable names as ChopScene v1)
# --------------------------------------------------------------------------- #
PROVIDERS = {
    "deepseek": {
        "label": "DeepSeek",
        "env": "DEEPSEEK_API_KEY",
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-v4-pro",
        "temperature": 1.0,
    },
    "chatgpt": {
        "label": "ChatGPT",
        "env": "CHATGPT_API_KEY",
        "base_url": None,
        "model": "gpt-4.1",
        "temperature": 1.0,
    },
    "ollama": {
        "label": "Local (Ollama)",
        "env": None,
        "base_url": "http://localhost:11434/v1",
        "model": "llama3.2:1b",
        "temperature": 0.7,
    },
}

# Offered in the drop-down next to the models Ollama already has. Names and download sizes: ollama.com/library, Dec 2026.
OLLAMA_SUGGESTED = [
    {"name": "llama3.2:3b", "gb": 2.0, "hint": "Light"},
    {"name": "qwen3.5:4b", "gb": 3.3, "hint": "Balanced"},
    {"name": "gemma4:e4b", "gb": 6.6, "hint": "Better"},
    {"name": "gpt-oss:20b", "gb": 14.0, "hint": "Strongest"},
]

TEST_SECONDS = 300.0        # a test run looks at this much of the video

PLACEHOLDER = "Enter your API"


def get_key(provider: str) -> str | None:
    env = PROVIDERS[provider]["env"]
    if not env:
        return "ollama"
    val = (os.environ.get(env) or "").strip().strip('"').strip("'")
    if not val or PLACEHOLDER in val:
        return None
    return val


def provider_status() -> dict:
    out = {}
    for pid, p in PROVIDERS.items():
        key = get_key(pid)
        out[pid] = {
            "label": p["label"],
            "configured": bool(key),
            "hint": ("…" + key[-4:]) if key and p["env"] else None,
            "needs_key": bool(p["env"]),
        }
    return out


def ollama_model() -> str:
    return os.environ.get("OLLAMA_MODEL") or PROVIDERS["ollama"]["model"]


def save_env(values: dict[str, str]) -> None:
    """Upsert KEY=value lines in .env and refresh os.environ."""
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    for key, val in values.items():
        os.environ[key] = val
        new = f'{key}="{val}"'
        for i, line in enumerate(lines):
            if line.split("=", 1)[0].strip() == key:
                lines[i] = new
                break
        else:
            lines.append(new)
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- #
# Options offered in the UI
# --------------------------------------------------------------------------- #
WHISPER_MODELS = [
    {"id": "tiny", "label": "Tiny", "hint": "Fastest, roughest"},
    {"id": "base", "label": "Base", "hint": "Fast"},
    {"id": "small", "label": "Small", "hint": "Balanced"},
    {"id": "medium", "label": "Medium", "hint": "Accurate, slower"},
    {"id": "large", "label": "Large", "hint": "Best, needs a strong GPU"},
]

CLIP_LENGTHS = [
    {"id": "short", "label": "Short", "min": 20, "max": 60, "hint": "20–60 s"},
    {"id": "standard", "label": "Standard", "min": 30, "max": 120, "hint": "30–120 s"},
    {"id": "long", "label": "Long", "min": 60, "max": 180, "hint": "1–3 min"},
    {"id": "story", "label": "Story", "min": 60, "max": 300, "hint": "1–5 min"},
]
