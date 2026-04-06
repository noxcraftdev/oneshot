"""
Theme system for oneshot-ai.

ThemePalette holds all color constants.
ThemeConfig bundles palette + font names + canvas dimensions + background style.
load_preset reads a bundled TOML preset by name.
find_font resolves a font file from OS paths, never raises.
get_bg / get_bg_large render the hex-rain background image.
"""

import dataclasses
import os
import random
import sys
from dataclasses import dataclass, field
from typing import Tuple

from PIL import Image, ImageDraw, ImageFont

if sys.version_info >= (3, 11):
    import tomllib
    from importlib.resources import files
else:
    import tomli as tomllib  # type: ignore[no-reuse]
    from importlib.resources import files

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------

RGB = Tuple[int, int, int]


@dataclass
class ThemePalette:
    bg_deep:    RGB = (13, 11, 20)
    hex_dim:    RGB = (42, 32, 65)
    accent:     RGB = (189, 147, 249)
    white:      RGB = (248, 248, 242)
    vs_bar:     RGB = (24, 25, 33)
    vs_bg:      RGB = (40, 42, 54)
    vs_ln:      RGB = (98, 114, 164)
    c_kw:       RGB = (255, 121, 198)
    c_str:      RGB = (241, 250, 140)
    c_num:      RGB = (189, 147, 249)
    c_cmt:      RGB = (98, 114, 164)
    c_builtin:  RGB = (139, 233, 253)
    c_fn:       RGB = (80, 250, 123)
    c_default:  RGB = (248, 248, 242)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

@dataclass
class ThemeConfig:
    palette:    ThemePalette = field(default_factory=ThemePalette)
    font_title: str = "NimbusSansNarrow-Bold"
    font_mono:  str = "DejaVuSansMono"
    background: str = "hex-rain"
    width:      int = 1080
    height:     int = 1920
    brand_name: str = ""


# ---------------------------------------------------------------------------
# Preset loader
# ---------------------------------------------------------------------------

def _toml_to_palette(data: dict) -> ThemePalette:
    p = data.get("palette", {})
    kwargs = {k: tuple(v) for k, v in p.items()}
    return ThemePalette(**kwargs)


def load_preset(name: str) -> ThemeConfig:
    """Load a bundled preset by name (e.g. 'dracula', 'nord', 'catppuccin')."""
    pkg = files("oneshot").joinpath(f"presets/{name}.toml")
    raw = pkg.read_bytes()
    data = tomllib.loads(raw.decode())

    palette = _toml_to_palette(data)
    fonts = data.get("fonts", {})
    return ThemeConfig(
        palette=palette,
        font_title=fonts.get("title", "NimbusSansNarrow-Bold"),
        font_mono=fonts.get("mono", "DejaVuSansMono"),
    )


# ---------------------------------------------------------------------------
# Font resolution
# ---------------------------------------------------------------------------

_MONO_BOLD_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    "/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf",
]

_MONO_REGULAR_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
]

_TITLE_PATHS = [
    "/usr/share/fonts/type1/urw-base35/NimbusSansNarrow-Bold.t1",
    "/usr/share/fonts/opentype/urw-base35/NimbusSansNarrow-Bold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


_FONT_CACHE: dict = {}


def find_font(config: ThemeConfig, size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    """
    Resolve a PIL font for the given config and size.
    Falls back gracefully -- never raises FileNotFoundError.
    Results are cached keyed on (font_path, size, bold) to avoid repeated disk lookups.
    """
    # Try title font when bold=True and font_title looks like a title face
    if bold and "nimbus" in config.font_title.lower():
        for path in _TITLE_PATHS:
            cache_key = (path, size, bold)
            if cache_key in _FONT_CACHE:
                return _FONT_CACHE[cache_key]
            if os.path.exists(path):
                try:
                    font = ImageFont.truetype(path, size)
                    _FONT_CACHE[cache_key] = font
                    return font
                except OSError:
                    pass

    candidates = _MONO_BOLD_PATHS if bold else _MONO_REGULAR_PATHS
    for path in candidates:
        cache_key = (path, size, bold)
        if cache_key in _FONT_CACHE:
            return _FONT_CACHE[cache_key]
        if os.path.exists(path):
            try:
                font = ImageFont.truetype(path, size)
                _FONT_CACHE[cache_key] = font
                return font
            except OSError:
                pass

    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Background rendering
# ---------------------------------------------------------------------------

_HEX_CHARS = list("0123456789abcdef")
_BOX_CHARS  = list("│─╭╰╮╯")

_BG_CACHE: dict = {}


def _render_hex_bg(config: ThemeConfig, w: int, h: int) -> Image.Image:
    img  = Image.new("RGB", (w, h), config.palette.bg_deep)
    draw = ImageDraw.Draw(img)
    font = find_font(config, 18, bold=False)
    rng  = random.Random(42)
    for y in range(0, h + 28, 28):
        for x in range(0, w + 22, 22):
            char = rng.choice(_HEX_CHARS) if rng.random() < 0.85 else rng.choice(_BOX_CHARS)
            brt  = rng.uniform(0.55, 1.25)
            col  = tuple(min(255, int(c * brt)) for c in config.palette.hex_dim)
            draw.text((x, y), char, font=font, fill=col)
    return img


def get_bg(config: ThemeConfig) -> Image.Image:
    """Return a cached copy of the standard background image."""
    key = ("std",) + dataclasses.astuple(config.palette) + (config.width, config.height)
    if key not in _BG_CACHE:
        _BG_CACHE[key] = _render_hex_bg(config, config.width, config.height)
    return _BG_CACHE[key].copy()


def get_bg_large(config: ThemeConfig, margin: int = 16) -> Image.Image:
    """Return a cached oversized background (width+2*margin, height+2*margin)."""
    key = ("large",) + dataclasses.astuple(config.palette) + (config.width, config.height, margin)
    if key not in _BG_CACHE:
        _BG_CACHE[key] = _render_hex_bg(
            config, config.width + margin * 2, config.height + margin * 2
        )
    return _BG_CACHE[key].copy()
