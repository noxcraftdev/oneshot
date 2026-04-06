"""
Voice generation module for oneshot-ai.

Provides a backend-agnostic interface for TTS with Kokoro+OpenVoice and edge-tts.
All heavy imports (torch, kokoro, openvoice, edge_tts) are lazy -- the module
imports cleanly even without those packages installed.
"""

from __future__ import annotations

import os
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path

from .config import VoiceConfig


# ---------------------------------------------------------------------------
# Abstract base
# ---------------------------------------------------------------------------

class VoiceBackend(ABC):
    @abstractmethod
    def generate(self, name: str, text: str, out_path: str, config: VoiceConfig) -> None:
        """Generate speech for text and write to out_path."""


# ---------------------------------------------------------------------------
# Kokoro + OpenVoice backend
# ---------------------------------------------------------------------------

class KokoroBackend(VoiceBackend):
    def __init__(self) -> None:
        self._kokoro = None
        self._converter = None
        self._sf_patched = False

    def _ensure_initialized(self, config: VoiceConfig) -> None:
        if self._kokoro is not None:
            return

        import numpy as np
        import soundfile as sf
        import torch
        import torchaudio

        # Monkey-patch torchaudio.load with soundfile backend (avoids sox/ffmpeg dep)
        if not self._sf_patched:
            def _sf_load(fp, **kw):
                d, sr = sf.read(str(fp), dtype="float32")
                if d.ndim == 1:
                    d = d[np.newaxis, :]
                else:
                    d = d.T
                return torch.from_numpy(d), sr

            torchaudio.load = _sf_load
            self._sf_patched = True

        # Pre-trust silero-vad so OpenVoice VAD doesn't prompt.
        # Pinned to v5.1 to avoid executing arbitrary remote code on tag updates.
        # Review this tag when upgrading silero-vad.
        torch.hub.load("snakers4/silero-vad:v5.1", model="silero_vad", trust_repo=True)

        from kokoro import KPipeline
        from openvoice.api import ToneColorConverter

        device = "cuda" if torch.cuda.is_available() else "cpu"
        ckpt = os.path.expanduser(config.openvoice_ckpt)

        self._kokoro = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")

        self._converter = ToneColorConverter(f"{ckpt}/converter/config.json", device=device)
        self._converter.load_ckpt(f"{ckpt}/converter/checkpoint.pth")

    def generate(self, name: str, text: str, out_path: str, config: VoiceConfig) -> None:
        import numpy as np
        import soundfile as sf
        import torch

        self._ensure_initialized(config)

        from openvoice import se_extractor

        ref = os.path.expanduser(config.reference) if config.reference else None
        tgt_se = None
        if ref:
            tgt_se, _ = se_extractor.get_se(ref, self._converter, vad=True)

        # --- Kokoro TTS ---
        chunks = []
        for _gs, _ps, audio in self._kokoro(text, voice=config.kokoro_base_voice, speed=config.speed):
            chunks.append(audio)
        if not chunks:
            raise ValueError(f"Kokoro produced no audio for segment '{name}'")
        base_wav = torch.cat(chunks).numpy()
        dur = len(base_wav) / 24000

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_kokoro:
            base_path = tmp_kokoro.name

        try:
            if tgt_se is not None and dur < config.min_duration:
                repeats = int(np.ceil(config.min_duration / dur))
                extended = np.tile(base_wav, repeats)[: int(config.min_duration * 24000)]
                sf.write(base_path, extended, 24000)
            else:
                sf.write(base_path, base_wav, 24000)

            if tgt_se is not None:
                src_se, _ = se_extractor.get_se(base_path, self._converter, vad=True)

                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_ov:
                    tmp_out = tmp_ov.name

                try:
                    self._converter.convert(
                        audio_src_path=base_path,
                        src_se=src_se,
                        tgt_se=tgt_se,
                        output_path=tmp_out,
                        tau=config.kokoro_tau,
                    )
                    converted, sr = sf.read(tmp_out)
                    trim_samples = int(dur * sr)
                    sf.write(out_path, converted[:trim_samples], sr)
                finally:
                    Path(tmp_out).unlink(missing_ok=True)
            else:
                # No reference -- use raw Kokoro output
                import shutil
                shutil.copy(base_path, out_path)
        finally:
            Path(base_path).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# edge-tts backend
# ---------------------------------------------------------------------------

_EDGE_TTS_VOICE_MAP: dict[str, str] = {
    "en": "en-US-GuyNeural",
    "en-US": "en-US-GuyNeural",
    "en-GB": "en-GB-RyanNeural",
    "pt": "pt-BR-AntonioNeural",
    "pt-BR": "pt-BR-AntonioNeural",
    "pt-PT": "pt-PT-DuarteNeural",
    "es": "es-ES-AlvaroNeural",
    "fr": "fr-FR-HenriNeural",
    "de": "de-DE-ConradNeural",
    "ja": "ja-JP-KeitaNeural",
    "zh": "zh-CN-YunxiNeural",
}


class EdgeTTSBackend(VoiceBackend):
    def generate(self, name: str, text: str, out_path: str, config: VoiceConfig) -> None:
        import asyncio

        import edge_tts

        voice = _EDGE_TTS_VOICE_MAP.get(config.language, "en-US-GuyNeural")

        async def _run() -> None:
            comm = edge_tts.Communicate(text, voice)
            await comm.save(out_path)

        asyncio.run(_run())


# ---------------------------------------------------------------------------
# Backend selection
# ---------------------------------------------------------------------------

def auto_backend(config: VoiceConfig) -> VoiceBackend:
    """Return the appropriate backend based on config.backend and environment."""
    backend = config.backend

    if backend == "kokoro":
        return KokoroBackend()

    if backend == "edge-tts":
        return EdgeTTSBackend()

    # "auto": prefer Kokoro when CUDA is available, fall back to edge-tts
    try:
        import torch  # noqa: F401
        if torch.cuda.is_available():
            return KokoroBackend()
    except ImportError:
        pass

    return EdgeTTSBackend()


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def generate_audio(
    segments: list[tuple[str, str]],
    audio_dir: str,
    slug: str,
    config: VoiceConfig,
) -> None:
    """Generate audio files for a list of (name, text) segments.

    Skips segments whose output file already exists (cache-friendly).
    """
    os.makedirs(audio_dir, exist_ok=True)
    backend = auto_backend(config)

    for segment_name, text in segments:
        out = Path(audio_dir) / f"{slug}_{segment_name}.wav"
        if not out.resolve().is_relative_to(Path(audio_dir).resolve()):
            raise ValueError(f"Segment name {segment_name!r} escapes audio directory")
        if out.exists():
            print(f"  {segment_name}: cached")
            continue
        print(f"  Generating: {segment_name}")
        backend.generate(segment_name, text, str(out), config)
        print(f"  Done: {segment_name} -> {out}")
