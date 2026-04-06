"""
oneshot.visuals.core -- universal rendering primitives.

All functions take a ThemeConfig and produce MoviePy clips.
No episode-specific logic lives here.
"""
import numpy as np
from PIL import Image, ImageDraw
from moviepy import (
    ImageClip, VideoClip, CompositeVideoClip, CompositeAudioClip,
)

from ..theme import ThemeConfig, find_font, get_bg, get_bg_large
from ._constants import (
    BAR_H, TAB_H, LN_W, PAD_X, PAD_Y, WIN_Y,
    TERM_PAD, LINE_SPACING, CORNER_R,
    TRAFFIC_LIGHTS,
    TITLE_MAX_W_RATIO, TITLE_LINE_SPACING, CLOSE_TITLE_SIZE,
    slot_h,
)
from ._utils import _auto_font_size, _animate_keyframes, _draw_accent_bars, _SCRATCH_DRAW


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
    _draw_accent_bars(draw, W, H, p.accent)

    MAX_W = int(W * TITLE_MAX_W_RATIO)
    body = list(lines)
    link_line = brand_line = None

    if body and (body[-1].lower().startswith("github.com") or body[-1].startswith("http")):
        link_line = body.pop()
    if body and body[-1].strip().lower() in (theme.brand_name.lower(), "nox craft", "noxcraft"):
        brand_line = body.pop()

    sized = []
    for i, text in enumerate(body):
        display = text.upper()
        sz = _auto_font_size(_SCRATCH_DRAW, display, MAX_W, theme)
        font = find_font(theme, sz, bold=True)
        bbox = _SCRATCH_DRAW.textbbox((0, 0), display, font=font)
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
        bf = find_font(theme, 44, bold=True)
        bb = draw.textbbox((0, 0), brand_label, font=bf)
        bx = (W - (bb[2] - bb[0])) // 2
        by = H - 80 - (60 if link_line else 0)
        draw.text((bx, by), brand_label, font=bf, fill=p.accent)

    if link_line:
        lf = find_font(theme, 40, bold=True)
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
    sized = []
    for i, text in enumerate(body):
        display = text.upper()
        sz = _auto_font_size(_SCRATCH_DRAW, display, MAX_W, theme)
        font = find_font(theme, sz, bold=True)
        bbox = _SCRATCH_DRAW.textbbox((0, 0), display, font=font)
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
    _draw_accent_bars(draw0, W, H, p.accent)
    if brand_line:
        bf = find_font(theme, 44, bold=True)
        bb = draw0.textbbox((0, 0), brand_label, font=bf)
        draw0.text(
            ((W - (bb[2] - bb[0])) // 2, H - 80 - (60 if link_line else 0)),
            brand_label, font=bf, fill=p.accent,
        )
    if link_line:
        lf = find_font(theme, 40, bold=True)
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
    _draw_accent_bars(draw, W, H, p.accent)

    title_font = find_font(theme, CLOSE_TITLE_SIZE, bold=True)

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
    brand_font = find_font(theme, 44, bold=True)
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
        _draw_accent_bars(draw, W, H, p.accent)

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
    _draw_accent_bars(draw_empty, W, H, p.accent)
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

    bbox = _SCRATCH_DRAW.textbbox((0, 0), text, font=font)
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
