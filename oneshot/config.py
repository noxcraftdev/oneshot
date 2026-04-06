"""
Config loader for oneshot-ai.

Reads a oneshot.toml file and returns an OneShotConfig with all
sections populated (missing sections get defaults, never crashes).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore[no-reuse]

from .theme import ThemeConfig, ThemePalette, load_preset


# ---------------------------------------------------------------------------
# Dimension map for format.type
# ---------------------------------------------------------------------------

_FORMAT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "short":     (1080, 1920),
    "landscape": (1920, 1080),
    "square":    (1080, 1080),
}


# ---------------------------------------------------------------------------
# Config dataclasses
# ---------------------------------------------------------------------------

@dataclass
class IdentityConfig:
    name:    str = ""
    tagline: str = ""


@dataclass
class VoiceConfig:
    backend:          str        = "auto"
    language:         str        = "en"
    speed:            float      = 1.05
    reference:        str | None = None
    kokoro_base_voice: str       = "af_heart"
    kokoro_tau:       float      = 0.7
    openvoice_ckpt:   str        = "~/.cache/openvoice/checkpoints_v2"
    min_duration:     float      = 8.0


@dataclass
class FormatConfig:
    type:             str = "short"
    target_duration:  int = 55
    max_title_cards:  int = 2


@dataclass
class MusicConfig:
    mode:  str        = "bundled"
    track: str | None = None


@dataclass
class YouTubeConfig:
    enabled:        bool       = True
    series:         str | None = None
    tags:           list[str]  = field(default_factory=list)
    category_id:    str        = "28"
    repo_link:      str | None = None
    client_secrets: str        = "~/.config/youtube_client_secrets.json"
    token_file:     str        = "~/.config/youtube_token.json"


@dataclass
class DistributionConfig:
    youtube: YouTubeConfig = field(default_factory=YouTubeConfig)


@dataclass
class OneShotConfig:
    identity:     IdentityConfig     = field(default_factory=IdentityConfig)
    theme:        ThemeConfig        = field(default_factory=ThemeConfig)
    voice:        VoiceConfig        = field(default_factory=VoiceConfig)
    format:       FormatConfig       = field(default_factory=FormatConfig)
    music:        MusicConfig        = field(default_factory=MusicConfig)
    distribution: DistributionConfig = field(default_factory=DistributionConfig)
    persona_file: str                = "persona.md"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _overlay_palette(base: ThemePalette, custom: dict) -> ThemePalette:
    """Return a new palette with custom color entries overlaid onto base."""
    merged = {
        f.name: getattr(base, f.name)
        for f in base.__dataclass_fields__.values()  # type: ignore[attr-defined]
    }
    for key, val in custom.items():
        if key in merged and isinstance(val, list):
            merged[key] = tuple(val)
    return ThemePalette(**merged)


def _build_theme(data: dict, fmt: FormatConfig) -> ThemeConfig:
    """Build ThemeConfig from [theme] TOML table and resolved FormatConfig."""
    preset_name = data.get("preset", "dracula")
    try:
        theme = load_preset(preset_name)
    except Exception:
        theme = ThemeConfig()

    # Overlay any custom palette colors
    custom = data.get("custom", {})
    if custom:
        theme.palette = _overlay_palette(theme.palette, custom)

    # Apply optional top-level theme overrides
    if "background" in data:
        theme.background = data["background"]
    if "font_title" in data:
        theme.font_title = data["font_title"]
    if "font_mono" in data:
        theme.font_mono = data["font_mono"]

    # Map format type to canvas dimensions
    width, height = _FORMAT_DIMENSIONS.get(fmt.type, (1080, 1920))
    theme.width  = width
    theme.height = height

    return theme


def _build_identity(data: dict) -> IdentityConfig:
    return IdentityConfig(
        name=data.get("name", ""),
        tagline=data.get("tagline", ""),
    )


def _build_voice(data: dict) -> VoiceConfig:
    return VoiceConfig(
        backend=data.get("backend", "auto"),
        language=data.get("language", "en"),
        speed=data.get("speed", 1.05),
        reference=data.get("reference"),
        kokoro_base_voice=data.get("kokoro_base_voice", "af_heart"),
        kokoro_tau=data.get("kokoro_tau", 0.7),
        openvoice_ckpt=data.get("openvoice_ckpt", "~/.cache/openvoice/checkpoints_v2"),
        min_duration=data.get("min_duration", 8.0),
    )


def _build_format(data: dict) -> FormatConfig:
    return FormatConfig(
        type=data.get("type", "short"),
        target_duration=data.get("target_duration", 55),
        max_title_cards=data.get("max_title_cards", 2),
    )


def _build_music(data: dict) -> MusicConfig:
    return MusicConfig(
        mode=data.get("mode", "bundled"),
        track=data.get("track"),
    )


def _build_youtube(data: dict) -> YouTubeConfig:
    return YouTubeConfig(
        enabled=data.get("enabled", True),
        series=data.get("series"),
        tags=data.get("tags", []),
        category_id=str(data.get("category_id", "28")),
        repo_link=data.get("repo_link"),
        client_secrets=data.get("client_secrets", "~/.config/youtube_client_secrets.json"),
        token_file=data.get("token_file", "~/.config/youtube_token.json"),
    )


def _build_distribution(data: dict) -> DistributionConfig:
    yt_data = data.get("youtube", {})
    return DistributionConfig(youtube=_build_youtube(yt_data))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def load_config(toml_path: str | Path) -> OneShotConfig:
    """
    Parse a oneshot.toml file and return a fully populated OneShotConfig.

    Missing sections silently fall back to defaults.
    [theme].preset loads a bundled preset; [theme].custom overlays colors.
    format.type drives the canvas dimensions set on ThemeConfig.
    """
    path = Path(toml_path)
    with path.open("rb") as fh:
        raw = tomllib.load(fh)

    identity = _build_identity(raw.get("identity", {}))
    fmt      = _build_format(raw.get("format", {}))
    theme    = _build_theme(raw.get("theme", {}), fmt)
    voice    = _build_voice(raw.get("voice", {}))
    music    = _build_music(raw.get("music", {}))
    dist     = _build_distribution(raw.get("distribution", {}))

    # Cross-section bindings
    theme.brand_name = identity.name

    # [persona] table is a convenience alias for persona_file at top level
    persona_file: str = raw.get("persona_file", "persona.md")
    persona_table = raw.get("persona", {})
    if "file" in persona_table:
        persona_file = persona_table["file"]

    return OneShotConfig(
        identity=identity,
        theme=theme,
        voice=voice,
        format=fmt,
        music=music,
        distribution=dist,
        persona_file=persona_file,
    )
