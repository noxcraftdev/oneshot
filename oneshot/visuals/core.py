"""
oneshot.visuals.core -- universal rendering primitives.

All functions take a ThemeConfig and produce MoviePy clips.
No episode-specific logic lives here.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy import (
    ImageClip, VideoClip, CompositeVideoClip, CompositeAudioClip,
)
from moviepy.video.fx import CrossFadeIn

from ..theme import ThemeConfig, find_font, get_bg, get_bg_large

# ---------------------------------------------------------------------------
# Layout constants (pixel-identical with nox_kit originals)
# ---------------------------------------------------------------------------

BAR_H = 38
TAB_H = 32
LN_W = 56
PAD_X = 14
PAD_Y = 10
WIN_Y = 230

TERM_PAD = 20
LINE_SPACING = 36
CORNER_R = 12

slot_h = 200

CLOSE_TITLE_SIZE = 108
TITLE_MAX_W_RATIO = 0.90
TITLE_LINE_SPACING = 10

_TRAFFIC_LIGHTS = [(255, 95, 86), (255, 189, 46), (39, 201, 63)]

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _title_font_path(theme: ThemeConfig) -> str:
    """Return first existing NimbusSansNarrow-Bold path, falling back gracefully."""
    import os
    candidates = [
        "/usr/share/fonts/opentype/urw-base35/NimbusSansNarrow-Bold.otf",
        "/usr/share/fonts/type1/urw-base35/NimbusSansNarrow-Bold.t1",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[-1]  # will fail loudly if nothing is present


def _title_font(theme: ThemeConfig, size: int) -> ImageFont.FreeTypeFont:
    path = _title_font_path(theme)
    return ImageFont.truetype(path, size)


def _auto_font_size(draw: ImageDraw.ImageDraw, text: str, max_w: int,
                    theme: ThemeConfig) -> int:
    """Binary-search the largest pt size where *text* fits within max_w pixels."""
    path = _title_font_path(theme)
    lo, hi = 36, 400
    while lo < hi - 1:
        mid = (lo + hi) // 2
        f = ImageFont.truetype(path, mid)
        bbox = draw.textbbox((0, 0), text, font=f)
        if (bbox[2] - bbox[0]) <= max_w:
            lo = mid
        else:
            hi = mid
    return lo


# ---------------------------------------------------------------------------
# Hook card
# ---------------------------------------------------------------------------

def _render_hook_frame(lines, theme: ThemeConfig, accent_lines=None) -> np.ndarray:
    """Render a single hook-card frame as an RGBA/RGB numpy array."""
    W, H = theme.width, theme.height
    p = theme.palette
    accent_lines = set(accent_lines or [])
    bg = get_bg(theme)
    draw = ImageDraw.Draw(bg)
    draw.rectangle([0, 0, W, 6], fill=p.accent)
    draw.rectangle([0, H - 6, W, H], fill=p.accent)

    MAX_W = int(W * TITLE_MAX_W_RATIO)
    body = list(lines)
    link_line = brand_line = None

    if body and (body[-1].lower().startswith("github.com") or body[-1].startswith("http")):
        link_line = body.pop()
    if body and body[-1].strip().lower() in (theme.brand_name.lower(), "nox craft", "noxcraft"):
        brand_line = body.pop()

    # measure sizes on a scratch surface so we don't mutate draw
    tmp_draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    sized = []
    for i, text in enumerate(body):
        display = text.upper()
        sz = _auto_font_size(tmp_draw, display, MAX_W, theme)
        font = _title_font(theme, sz)
        bbox = tmp_draw.textbbox((0, 0), display, font=font)
        sized.append({
            "text": display, "font": font,
            "w": bbox[2] - bbox[0], "h": bbox[3] - bbox[1],
            "accent": i in accent_lines,
        })

    total_h = sum(s["h"] for s in sized) + TITLE_LINE_SPACING * max(len(sized) - 1, 0)
    bottom_reserve = 0
    if brand_line:
        bottom_reserve += 70
    if link_line:
        bottom_reserve += 60
    y = (H - total_h - bottom_reserve) // 2

    for s in sized:
        color = p.accent if s["accent"] else p.white
        x = (W - s["w"]) // 2
        draw.text((x, y), s["text"], font=s["font"], fill=color)
        y += s["h"] + TITLE_LINE_SPACING

    brand_label = theme.brand_name.upper() if theme.brand_name else "NOX CRAFT"
    if brand_line:
        bf = _title_font(theme, 44)
        bb = draw.textbbox((0, 0), brand_label, font=bf)
        bx = (W - (bb[2] - bb[0])) // 2
        by = H - 80 - (60 if link_line else 0)
        draw.text((bx, by), brand_label, font=bf, fill=p.accent)

    if link_line:
        lf = _title_font(theme, 40)
        lb = draw.textbbox((0, 0), link_line, font=lf)
        lx = (W - (lb[2] - lb[0])) // 2
        draw.text((lx, H - 80), link_line, font=lf, fill=p.vs_ln)

    return np.array(bg)


def make_hook_card(lines, duration: float, theme: ThemeConfig,
                   accent_lines=None) -> ImageClip:
    """Static hook card: auto-sized ALL CAPS editorial."""
    return ImageClip(_render_hook_frame(lines, theme, accent_lines)).with_duration(duration)


# ---------------------------------------------------------------------------
# Animated hook card
# ---------------------------------------------------------------------------

def _render_hook_keyframes(lines, theme: ThemeConfig, accent_lines=None):
    """Render N+1 keyframes: bg-only, then each body line added progressively."""
    W, H = theme.width, theme.height
    p = theme.palette
    accent_lines = set(accent_lines or [])
    body = list(lines)
    link_line = brand_line = None

    if body and (body[-1].lower().startswith("github.com") or body[-1].startswith("http")):
        link_line = body.pop()
    if body and body[-1].strip().lower() in (theme.brand_name.lower(), "nox craft", "noxcraft"):
        brand_line = body.pop()

    MAX_W = int(W * TITLE_MAX_W_RATIO)
    tmp_draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    sized = []
    for i, text in enumerate(body):
        display = text.upper()
        sz = _auto_font_size(tmp_draw, display, MAX_W, theme)
        font = _title_font(theme, sz)
        bbox = tmp_draw.textbbox((0, 0), display, font=font)
        sized.append({
            "text": display, "font": font,
            "w": bbox[2] - bbox[0], "h": bbox[3] - bbox[1],
            "accent": i in accent_lines,
        })

    total_h = sum(s["h"] for s in sized) + TITLE_LINE_SPACING * max(len(sized) - 1, 0)
    bottom_reserve = 0
    if brand_line:
        bottom_reserve += 70
    if link_line:
        bottom_reserve += 60
    y_start = (H - total_h - bottom_reserve) // 2

    brand_label = theme.brand_name.upper() if theme.brand_name else "NOX CRAFT"

    keyframes = []

    # keyframe 0: bg + bars + brand/link (always visible)
    bg0 = get_bg(theme)
    draw0 = ImageDraw.Draw(bg0)
    draw0.rectangle([0, 0, W, 6], fill=p.accent)
    draw0.rectangle([0, H - 6, W, H], fill=p.accent)
    if brand_line:
        bf = _title_font(theme, 44)
        bb = draw0.textbbox((0, 0), brand_label, font=bf)
        draw0.text(
            ((W - (bb[2] - bb[0])) // 2, H - 80 - (60 if link_line else 0)),
            brand_label, font=bf, fill=p.accent,
        )
    if link_line:
        lf = _title_font(theme, 40)
        lb = draw0.textbbox((0, 0), link_line, font=lf)
        draw0.text(((W - (lb[2] - lb[0])) // 2, H - 80), link_line, font=lf, fill=p.vs_ln)
    keyframes.append(np.array(bg0))

    # keyframes 1..N: add one body line each
    for n in range(len(sized)):
        bg = Image.fromarray(keyframes[0].copy())
        draw = ImageDraw.Draw(bg)
        y = y_start
        for i in range(n + 1):
            s = sized[i]
            color = p.accent if s["accent"] else p.white
            x = (W - s["w"]) // 2
            draw.text((x, y), s["text"], font=s["font"], fill=color)
            y += s["h"] + TITLE_LINE_SPACING
        keyframes.append(np.array(bg))

    return keyframes


def _animate_keyframes(keyframes, duration: float,
                       stagger_s: float = 0.12, fade_s: float = 0.25) -> VideoClip:
    n_kf = len(keyframes)

    def make_frame(t):
        idx = min(n_kf - 2, int(t / stagger_s))
        local_t = t - idx * stagger_s
        alpha = max(0.0, min(1.0, local_t / fade_s))
        if alpha <= 0.0:
            return keyframes[idx]
        if alpha >= 1.0:
            return keyframes[idx + 1]
        a = keyframes[idx].astype(np.float32)
        b = keyframes[idx + 1].astype(np.float32)
        return ((1 - alpha) * a + alpha * b).astype(np.uint8)

    return VideoClip(make_frame, duration=duration).with_fps(30)


def make_animated_hook_card(lines, duration: float, theme: ThemeConfig,
                            accent_lines=None, stagger_s: float = 0.12,
                            fade_s: float = 0.25) -> VideoClip:
    """Staggered line fade-in hook card."""
    keyframes = _render_hook_keyframes(lines, theme, accent_lines)
    return _animate_keyframes(keyframes, duration, stagger_s, fade_s)


# ---------------------------------------------------------------------------
# Close card
# ---------------------------------------------------------------------------

def make_close_card(title_lines, duration: float, theme: ThemeConfig,
                    product_name=None, product_link=None,
                    accent_lines=None) -> ImageClip:
    """Close card: fixed 108pt title, attribution section at bottom."""
    W, H = theme.width, theme.height
    p = theme.palette
    accent_lines = set(accent_lines or [])
    bg = get_bg(theme)
    draw = ImageDraw.Draw(bg)
    draw.rectangle([0, 0, W, 6], fill=p.accent)
    draw.rectangle([0, H - 6, W, H], fill=p.accent)

    title_font = _title_font(theme, CLOSE_TITLE_SIZE)

    sized = []
    for i, text in enumerate(title_lines):
        display = text.upper()
        bbox = draw.textbbox((0, 0), display, font=title_font)
        sized.append({
            "text": display,
            "w": bbox[2] - bbox[0], "h": bbox[3] - bbox[1],
            "accent": i in accent_lines,
        })

    BOTTOM_SECTION_H = 290 if product_name else 100
    total_title_h = sum(s["h"] for s in sized) + TITLE_LINE_SPACING * max(len(sized) - 1, 0)
    title_area_h = H - BOTTOM_SECTION_H
    y = (title_area_h - total_title_h) // 2

    for s in sized:
        color = p.accent if s["accent"] else p.white
        x = (W - s["w"]) // 2
        draw.text((x, y), s["text"], font=title_font, fill=color)
        y += s["h"] + TITLE_LINE_SPACING

    # Attribution section
    div_y = H - BOTTOM_SECTION_H + 10
    draw.rectangle([80, div_y, W - 80, div_y + 1], fill=p.hex_dim)

    if product_name:
        pf = find_font(theme, 54, bold=True)
        pb = draw.textbbox((0, 0), product_name, font=pf)
        draw.text(((W - (pb[2] - pb[0])) // 2, div_y + 18), product_name,
                  font=pf, fill=p.accent)
        ph = pb[3] - pb[1]

        if product_link:
            lf = find_font(theme, 34, bold=False)
            lb = draw.textbbox((0, 0), product_link, font=lf)
            draw.text(((W - (lb[2] - lb[0])) // 2, div_y + 18 + ph + 12),
                      product_link, font=lf, fill=p.vs_ln)

    brand_label = theme.brand_name.upper() if theme.brand_name else "NOX CRAFT"
    brand_font = _title_font(theme, 44)
    bb = draw.textbbox((0, 0), brand_label, font=brand_font)
    draw.text(((W - (bb[2] - bb[0])) // 2, H - 75), brand_label,
              font=brand_font, fill=p.accent)

    return ImageClip(np.array(bg)).with_duration(duration)


# ---------------------------------------------------------------------------
# Stats card
# ---------------------------------------------------------------------------

def make_stats_card(stats, duration: float, theme: ThemeConfig,
                    animated: bool = True) -> VideoClip:
    """Big number + label card.

    stats: list of (number_text, label_text, color) tuples.
    """
    W, H = theme.width, theme.height
    p = theme.palette
    n = len(stats)
    total_h = n * slot_h
    y_start = (H - total_h) // 2

    def _render() -> np.ndarray:
        bg = get_bg(theme)
        draw = ImageDraw.Draw(bg)
        draw.rectangle([0, 0, W, 6], fill=p.accent)
        draw.rectangle([0, H - 6, W, H], fill=p.accent)

        big_font = find_font(theme, 160, bold=True)
        label_font = find_font(theme, 36, bold=False)

        y = y_start
        for num_text, label_text, color in stats:
            nb = draw.textbbox((0, 0), num_text, font=big_font)
            nx = (W - (nb[2] - nb[0])) // 2
            draw.text((nx, y), num_text, font=big_font, fill=color)
            lb = draw.textbbox((0, 0), label_text, font=label_font)
            lx = (W - (lb[2] - lb[0])) // 2
            label_y = y + (nb[3] - nb[1]) + 8
            draw.text((lx, label_y), label_text, font=label_font, fill=p.vs_ln)
            y += slot_h

        return np.array(bg)

    if not animated:
        return ImageClip(_render()).with_duration(duration)

    bg_empty = get_bg(theme)
    draw_empty = ImageDraw.Draw(bg_empty)
    draw_empty.rectangle([0, 0, W, 6], fill=p.accent)
    draw_empty.rectangle([0, H - 6, W, H], fill=p.accent)
    frame_empty = np.array(bg_empty)
    frame_full = _render()
    fade_s = 0.4

    def make_frame(t):
        alpha = max(0.0, min(1.0, t / fade_s))
        if alpha <= 0.0:
            return frame_empty
        if alpha >= 1.0:
            return frame_full
        a = frame_empty.astype(np.float32)
        b = frame_full.astype(np.float32)
        return ((1 - alpha) * a + alpha * b).astype(np.uint8)

    return VideoClip(make_frame, duration=duration).with_fps(30)


# ---------------------------------------------------------------------------
# Callout overlay
# ---------------------------------------------------------------------------

def overlay_callout(clip, text: str, theme: ThemeConfig,
                    y_pos=None, time_range=None,
                    accent_color=None) -> CompositeVideoClip:
    """Overlay a text callout badge on top of a recording clip."""
    W, H = theme.width, theme.height
    p = theme.palette
    if accent_color is None:
        accent_color = p.accent
    if y_pos is None:
        y_pos = H // 2 + 200
    t_start = time_range[0] if time_range else 0
    t_end = time_range[1] if time_range else clip.duration

    font = find_font(theme, 56, bold=True)
    pad_x, pad_y = 24, 12

    tmp = Image.new("RGB", (10, 10))
    tmp_d = ImageDraw.Draw(tmp)
    bbox = tmp_d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]

    badge_w = tw + pad_x * 2
    badge_h = th + pad_y * 2
    badge_x = (W - badge_w) // 2

    badge_img = Image.new("RGBA", (badge_w, badge_h), (0, 0, 0, 0))
    badge_draw = ImageDraw.Draw(badge_img)
    bg_color = tuple(accent_color) + (220,)
    badge_draw.rounded_rectangle([0, 0, badge_w, badge_h], radius=10, fill=bg_color)
    badge_draw.text((pad_x, pad_y), text, font=font, fill=(255, 255, 255, 255))

    badge_clip = (
        ImageClip(np.array(badge_img))
        .with_duration(t_end - t_start)
        .with_start(t_start)
        .with_position((badge_x, y_pos))
    )

    return CompositeVideoClip([clip, badge_clip], size=(W, H)).with_duration(clip.duration)


# ---------------------------------------------------------------------------
# Drifting background
# ---------------------------------------------------------------------------

def make_drifting_bg(duration: float, theme: ThemeConfig,
                     drift_px: int = 8) -> VideoClip:
    """Slow-pan across a slightly oversized background."""
    W, H = theme.width, theme.height
    big = get_bg_large(theme, drift_px)
    big_arr = np.array(big)

    def make_frame(t):
        progress = t / max(duration, 0.001)
        dx = int(drift_px * progress)
        dy = int(drift_px * progress * 0.5)
        return big_arr[dy:dy + H, dx:dx + W]

    return VideoClip(make_frame, duration=duration).with_fps(30)
