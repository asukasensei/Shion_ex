from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import wave
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from uuid import uuid4

from contracts.presentation import VoicePlan
from voice.voice import Voice


class VoiceGenerator:
    def __init__(
        self,
        tts_model: Any | None = None,
        *,
        output_dir: str | Path | None = None,
        player: Callable[[str], None] | None = None,
        auto_play: bool = True,
        voice: Voice | None = None,
    ) -> None:
        self.tts_model = tts_model
        self.output_dir = Path(output_dir) if output_dir is not None else Path(__file__).parent / "output"
        self.player = player if player is not None else (_default_audio_player if auto_play else None)
        self.voice = voice or Voice()
        self.last_errors: list[dict[str, Any]] = []
        self.played: list[str] = []

    def generate(self, plan: VoicePlan) -> list[str]:
        self.last_errors = []
        if not plan.enabled:
            return []
        audio_paths: list[str] = []
        for chunk in self.voice.merge_short_chunks(plan.chunks):
            audio_path = self._synthesize_chunk(chunk, plan.voice_config)
            if audio_path:
                audio_paths.append(str(audio_path))
        return audio_paths

    def generate_and_play(self, plan: VoicePlan) -> list[str]:
        self.last_errors = []
        if not plan.enabled:
            return []
        chunks = self.voice.merge_short_chunks(plan.chunks)
        if not chunks:
            return []

        audio_paths: list[str] = []
        parallelism = _bounded_int(
            plan.voice_config.get("tts_parallelism") or plan.voice_config.get("parallelism") or 2,
            minimum=1,
            maximum=4,
        )
        if parallelism <= 1 or len(chunks) == 1:
            for chunk in chunks:
                audio_path = self._synthesize_chunk(chunk, plan.voice_config)
                if not audio_path:
                    continue
                audio_paths.append(audio_path)
                self.play([audio_path])
            return audio_paths

        with ThreadPoolExecutor(max_workers=parallelism, thread_name_prefix="shion-tts") as executor:
            futures = [executor.submit(self._synthesize_chunk, chunk, plan.voice_config) for chunk in chunks]
            for future in futures:
                audio_path = future.result()
                if not audio_path:
                    continue
                audio_paths.append(audio_path)
                self.play([audio_path])
        return audio_paths

    def play(self, audio_paths: list[str]) -> None:
        for audio_path in audio_paths:
            self.played.append(audio_path)
            if self.player is None:
                continue
            try:
                self.player(audio_path)
            except Exception as error:
                self.last_errors.append({"audio_path": audio_path, "error": str(error)})

    def _synthesize_chunk(self, chunk, voice_config: dict[str, Any]) -> str | None:
        payload = self.voice.prepare_tts_payload(chunk, voice_config)
        try:
            if self.tts_model is None:
                audio_path = self._fake_synthesize(payload["text"], payload["voice_config"])
            else:
                audio_path = self.tts_model.synthesize(payload["text"], payload["voice_config"])
            return str(audio_path) if audio_path else None
        except Exception as error:
            self.last_errors.append({"chunk_index": chunk.index, "error": str(error)})
            return None

    def _fake_synthesize(self, text: str, voice_config: dict[str, Any]) -> str:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        trace_id = _safe_file_part(str(voice_config.get("trace_id") or "trace"))
        chunk_index = int(voice_config.get("chunk_index") or 0)
        path = self.output_dir / f"{trace_id}_{chunk_index}_{uuid4().hex[:8]}.wav"
        self._write_silent_wav(path, duration_ms=max(120, min(800, len(text) * 35)))
        return str(path.resolve())

    def _write_silent_wav(self, path: Path, *, duration_ms: int) -> None:
        sample_rate = 16000
        frame_count = max(1, int(sample_rate * duration_ms / 1000))
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(sample_rate)
            handle.writeframes(b"\x00\x00" * frame_count)


def _safe_file_part(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", value).strip("_")
    return cleaned[:64] or "trace"


def _default_audio_player(audio_path: str) -> None:
    path = Path(audio_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"audio file does not exist: {path}")
    if path.suffix.lower() not in {".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".wma"}:
        return
    if path.suffix.lower() == ".wav" and os.name == "nt":
        import winsound

        winsound.PlaySound(str(path), winsound.SND_FILENAME)
        return
    if os.name == "nt":
        _play_with_hidden_powershell(path)
        return
    if os.name == "posix":
        if os.uname().sysname == "Darwin":
            subprocess.run(["afplay", str(path)], check=True)
            return
        for command in (["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"], ["mpg123", "-q"], ["paplay"], ["aplay"]):
            executable = shutil.which(command[0])
            if executable is None:
                continue
            subprocess.run([executable, *command[1:], str(path)], check=True)
            return
        raise RuntimeError("no headless audio player found")


def _play_with_hidden_powershell(path: Path, *, timeout_s: int = 180) -> None:
    executable = shutil.which("powershell.exe") or shutil.which("powershell")
    if executable is None:
        raise RuntimeError("powershell is required for hidden audio playback")
    uri = path.as_uri().replace("'", "''")
    script = f"""
Add-Type -AssemblyName PresentationCore
$ErrorActionPreference = 'Stop'
$done = $false
$player = New-Object System.Windows.Media.MediaPlayer
$player.add_MediaEnded({{ $script:done = $true }})
$player.add_MediaFailed({{ $script:done = $true }})
$player.Open([Uri]::new('{uri}'))
$deadline = (Get-Date).AddSeconds({timeout_s})
while (-not $player.NaturalDuration.HasTimeSpan -and (Get-Date) -lt $deadline) {{
    Start-Sleep -Milliseconds 50
}}
$player.Play()
while (-not $done -and (Get-Date) -lt $deadline) {{
    Start-Sleep -Milliseconds 100
}}
$player.Close()
"""
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(
        [executable, "-NoProfile", "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=timeout_s + 5,
        creationflags=creationflags,
    )


def _bounded_int(value: Any, *, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = minimum
    return max(minimum, min(maximum, parsed))
