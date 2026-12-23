"""Local Piper narration adapter. Missing local prerequisites are explicit errors."""

import shutil
import subprocess
from pathlib import Path

from app.core.config import settings
from app.services.storage_paths import resolve_output_path


def piper_status() -> dict:
    binary = settings.PIPER_BINARY or shutil.which("piper")
    model = settings.PIPER_MODEL
    return {
        "provider": "piper",
        "local": True,
        "available": bool(binary and model and Path(model).is_file()),
        "binary_configured": bool(binary),
        "model_configured": bool(model and Path(model).is_file()),
        "voice": settings.PIPER_VOICE,
    }


def espeak_status() -> dict:
    binary = shutil.which("espeak-ng")
    return {
        "provider": "espeak-ng",
        "local": True,
        "available": binary is not None,
        "binary_configured": binary is not None,
        "voice": settings.ESPEAK_VOICE,
    }


def synthesize(text: str, output_relative: str) -> dict:
    status = piper_status()
    if not status["available"]:
        raise RuntimeError("Piper is not configured. Set PIPER_BINARY and PIPER_MODEL to local files.")
    binary = settings.PIPER_BINARY or shutil.which("piper")
    output = resolve_output_path(output_relative)
    command = [binary, "--model", settings.PIPER_MODEL, "--output_file", str(output)]
    if settings.PIPER_CONFIG:
        command.extend(["--config", settings.PIPER_CONFIG])
    subprocess.run(command, input=text, text=True, capture_output=True, check=True, timeout=600, shell=False)
    return {"path": output_relative, "bytes": output.stat().st_size, "provider": "piper", "voice": settings.PIPER_VOICE}


def synthesize_espeak(text: str, output_relative: str) -> dict:
    """Generate actual local speech with the installed eSpeak NG engine."""
    if not text.strip():
        raise ValueError("Narration text cannot be empty")
    binary = shutil.which("espeak-ng")
    if not binary:
        raise RuntimeError("eSpeak NG is not installed")
    output = resolve_output_path(output_relative)
    voice = settings.ESPEAK_VOICE
    command = [binary, "--stdout", "--stdin", "-v", voice]
    result = subprocess.run(
        command,
        input=text.encode("utf-8"),
        text=False,
        capture_output=True,
        check=True,
        timeout=600,
        shell=False,
    )
    if not result.stdout.startswith(b"RIFF"):
        raise RuntimeError("eSpeak NG did not return a valid WAV stream")
    output.write_bytes(result.stdout)
    return {"path": output_relative, "bytes": output.stat().st_size, "provider": "espeak-ng", "voice": voice}
