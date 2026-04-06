"""
Project scaffold for oneshot-ai.

Creates a ready-to-use project directory with a oneshot.toml template,
starter persona.md, and the expected output subdirectories.
"""

from __future__ import annotations

import os
from pathlib import Path


_TOML_TEMPLATE = """\
[identity]
name = "My Channel"
# tagline = "What I make"

[theme]
preset = "dracula"  # dracula, nord, catppuccin
# background = "hex-rain"

[voice]
backend = "auto"  # auto, kokoro, edge-tts
# language = "en"
# speed = 1.05
# reference = "voice-samples/my_voice.wav"

[format]
type = "short"  # short (9:16), landscape (16:9), square (1:1)
# target_duration = 55

# [distribution.youtube]
# enabled = true
# series = "my-series"
# tags = ["tag1", "tag2"]
"""

_PERSONA_TEMPLATE = """\
# Persona

## Voice Principles
- [What makes your content voice distinctive]
- [Tone: casual, professional, irreverent, etc.]

## Content Rules
- [What topics you cover]
- [Quality standards]

## Anti-patterns
- [What to avoid]
"""

_DIRS = ["voice-samples", "audio", "output", "content"]


def init(project_dir: str | None = None) -> None:
    """Scaffold a new oneshot project directory.

    Creates the directory structure, a commented oneshot.toml template,
    and a starter persona.md if they do not already exist.
    """
    root = Path(project_dir).resolve() if project_dir else Path.cwd()
    root.mkdir(parents=True, exist_ok=True)

    for name in _DIRS:
        (root / name).mkdir(exist_ok=True)

    toml_path = root / "oneshot.toml"
    if not toml_path.exists():
        toml_path.write_text(_TOML_TEMPLATE)

    persona_path = root / "persona.md"
    if not persona_path.exists():
        persona_path.write_text(_PERSONA_TEMPLATE)

    print(f"Project initialized at {root}")
    print()
    print("Next steps:")
    print(f"  1. Edit {toml_path} — set your channel name, theme, and voice backend")
    print(f"  2. Edit {persona_path} — define your content voice and rules")
    print("  3. Add a voice reference sample to voice-samples/ (optional)")
    print("  4. Run: oneshot voice oneshot.toml --slug ep01 --segments-file content/ep01.json")
