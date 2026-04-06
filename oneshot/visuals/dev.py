"""
oneshot.visuals.dev -- developer-focused rendering (VS Code reveal, terminal, recordings).

All functions take a ThemeConfig and produce MoviePy clips.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy import (
    ImageClip, VideoClip, VideoFileClip, CompositeVideoClip,
    concatenate_videoclips,
)
from moviepy import vfx
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Comment, Keyword, Name, Number, String

from ..theme import ThemeConfig, find_font, get_bg
from ._constants import (
    BAR_H, TAB_H, LN_W, PAD_X, PAD_Y, WIN_Y,
    TERM_PAD, LINE_SPACING, CORNER_R,
    TRAFFIC_LIGHTS,
)
from ._utils import _animate_keyframes, _crossfade_frames

# Module-level lexer singleton -- avoids reinstantiating on every tokenize call
_PYTHON_LEXER = PythonLexer()

# ---------------------------------------------------------------------------
# Font cache (per ThemeConfig instance)
# ---------------------------------------------------------------------------

_CODE_FONT_CACHE: dict = {}


def _code_font(theme: ThemeConfig) -> ImageFont.FreeTypeFont:
    key = (theme.font_mono, theme.font_title, "code")
    if key not in _CODE_FONT_CACHE:
        _CODE_FONT_CACHE[key] = find_font(theme, 24, bold=False)
    return _CODE_FONT_CACHE[key]


def _sm_font(theme: ThemeConfig) -> ImageFont.FreeTypeFont:
    key = (theme.font_mono, theme.font_title, "sm")
    if key not in _CODE_FONT_CACHE:
        _CODE_FONT_CACHE[key] = find_font(theme, 18, bold=False)
    return _CODE_FONT_CACHE[key]


def _code_metrics(theme: ThemeConfig):
    key = (theme.font_mono, theme.font_title, "metrics")
    if key not in _CODE_FONT_CACHE:
        p = ImageDraw.Draw(Image.new("RGB", (200, 60)))
        b = p.textbbox((0, 0), "X", font=_code_font(theme))
        _CODE_FONT_CACHE[key] = (b[2] - b[0], int((b[3] - b[1]) * 1.5))
    return _CODE_FONT_CACHE[key]


# ---------------------------------------------------------------------------
# Syntax highlighting helpers
# ---------------------------------------------------------------------------

def _token_color(ttype, p):
    if ttype in Comment:       return p.c_cmt
    if ttype in Keyword:       return p.c_kw
    if ttype in String:        return p.c_str
    if ttype in Number:        return p.c_num
    if ttype in Name.Builtin:  return p.c_builtin
    if ttype in Name.Function: return p.c_fn
    return p.c_default


def _tokenize_code(code: str, theme: ThemeConfig):
    p = theme.palette
    lines = [[]]
    for ttype, value in lex(code, _PYTHON_LEXER):
        color = _token_color(ttype, p)
        parts = value.split("\n")
        for i, part in enumerate(parts):
            if part:
                lines[-1].append((part, color))
            if i < len(parts) - 1:
                lines.append([])
    while lines and not lines[-1]:
        lines.pop()
    return lines


# ---------------------------------------------------------------------------
# VS Code frame renderer
# ---------------------------------------------------------------------------

def _render_vscode_frame(tokenized, code_lines, filename: str,
                         n_full: int, theme: ThemeConfig,
                         partial_chars=None) -> np.ndarray:
    W, H = theme.width, theme.height
    p = theme.palette
    char_w, line_h = _code_metrics(theme)
    n_lines = len(tokenized)
    WIN_H = BAR_H + TAB_H + PAD_Y + n_lines * line_h + PAD_Y

    bg = get_bg(theme)
    draw = ImageDraw.Draw(bg)

    code_font = _code_font(theme)
    sm_font = _sm_font(theme)

    # window background
    draw.rectangle([0, WIN_Y, W, WIN_Y + WIN_H], fill=p.vs_bg)

    # title bar
    draw.rectangle([0, WIN_Y, W, WIN_Y + BAR_H], fill=p.vs_bar)
    dot_y = WIN_Y + BAR_H // 2
    for i, c in enumerate(TRAFFIC_LIGHTS):
        cx = 16 + i * 22
        draw.ellipse([cx - 6, dot_y - 6, cx + 6, dot_y + 6], fill=c)
    fb = draw.textbbox((0, 0), filename, font=sm_font)
    draw.text(
        ((W - (fb[2] - fb[0])) // 2, WIN_Y + (BAR_H - (fb[3] - fb[1])) // 2),
        filename, font=sm_font, fill=(160, 160, 175),
    )

    # tab bar
    TAB_Y = WIN_Y + BAR_H
    draw.rectangle([0, TAB_Y, W, TAB_Y + TAB_H], fill=p.vs_bg)
    tab_label = f"  {filename}"
    draw.text((10, TAB_Y + 8), tab_label, font=sm_font, fill=p.white)
    tab_bbox = draw.textbbox((10, TAB_Y + 8), tab_label, font=sm_font)
    draw.rectangle([0, TAB_Y + TAB_H - 2, tab_bbox[2] + 10, TAB_Y + TAB_H], fill=p.accent)

    # code area
    code_y = TAB_Y + TAB_H + PAD_Y
    for i, line_tokens in enumerate(tokenized):
        ly = code_y + i * line_h
        ln = str(i + 1)
        lb = draw.textbbox((0, 0), ln, font=code_font)
        draw.text((LN_W - (lb[2] - lb[0]) - 6, ly), ln,
                  font=code_font, fill=p.vs_ln)
        cx_pos = LN_W + PAD_X

        if i < n_full:
            for text, color in line_tokens:
                draw.text((cx_pos, ly), text, font=code_font, fill=color)
                tb = draw.textbbox((cx_pos, ly), text, font=code_font)
                cx_pos += tb[2] - tb[0]
            if i == n_full - 1 and partial_chars is None:
                draw.text((cx_pos + 1, ly), "\u258a", font=code_font, fill=p.accent)
        elif partial_chars is not None and i == n_full:
            drawn = 0
            for text, color in line_tokens:
                rem = partial_chars - drawn
                if rem <= 0:
                    break
                seg = text[:rem]
                if seg:
                    draw.text((cx_pos, ly), seg, font=code_font, fill=color)
                    tb = draw.textbbox((cx_pos, ly), seg, font=code_font)
                    cx_pos += tb[2] - tb[0]
                drawn += len(text)
            draw.text((cx_pos + 1, ly), "\u258a", font=code_font, fill=p.accent)

    return np.array(bg)


# ---------------------------------------------------------------------------
# Public: code reveal
# ---------------------------------------------------------------------------

def make_code_reveal(code_text: str, filename: str, duration: float,
                     theme: ThemeConfig, paste_lines=None,
                     paste_dur: float = 0.25) -> VideoClip:
    """VS Code code reveal with typing animation.

    paste_lines: set of line indices that appear instantly (shebangs, docstrings, blanks).
                 If None, auto-detects blank lines only.
    """
    tokenized = _tokenize_code(code_text, theme)
    code_lines = code_text.splitlines()
    n = len(tokenized)

    if paste_lines is None:
        paste_lines = set()
    instant_idx = paste_lines | {i for i, r in enumerate(code_lines) if len(r.rstrip()) == 0}
    n_instant = len(instant_idx)
    n_typed = n - n_instant
    type_dur = max(0.01, (duration - n_instant * paste_dur) / max(n_typed, 1))

    clips = []
    print(f"    Code reveal: {n} lines (instant={n_instant}x{paste_dur}s, typed={n_typed}x{type_dur:.2f}s)")
    for i in range(n):
        raw = code_lines[i] if i < len(code_lines) else ""
        n_chars = len(raw.rstrip())
        if i in instant_idx or n_chars == 0:
            clips.append(
                ImageClip(
                    _render_vscode_frame(tokenized, code_lines, filename, i + 1, theme)
                ).with_duration(paste_dur)
            )
        else:
            t3 = type_dur / 3
            clips.append(
                ImageClip(
                    _render_vscode_frame(tokenized, code_lines, filename, i,
                                         theme, max(1, n_chars // 3))
                ).with_duration(t3)
            )
            clips.append(
                ImageClip(
                    _render_vscode_frame(tokenized, code_lines, filename, i,
                                         theme, max(2, 2 * n_chars // 3))
                ).with_duration(t3)
            )
            clips.append(
                ImageClip(
                    _render_vscode_frame(tokenized, code_lines, filename, i + 1, theme)
                ).with_duration(type_dur - 2 * t3)
            )

    return concatenate_videoclips(clips, method="compose")


# ---------------------------------------------------------------------------
# Public: terminal card
# ---------------------------------------------------------------------------

def make_terminal_card(title: str, lines, duration: float, theme: ThemeConfig,
                       animated: bool = True) -> VideoClip:
    """Fake terminal window with lines appearing one at a time.

    lines: list of (text, color) tuples.
    """
    W, H = theme.width, theme.height
    p = theme.palette

    term_h = BAR_H + TERM_PAD + len(lines) * LINE_SPACING + TERM_PAD
    term_w = W - 80
    term_x = (W - term_w) // 2
    term_y = (H - term_h) // 2

    font = find_font(theme, 28, bold=False)
    sm_font = _sm_font(theme)

    def _render_frame(n_visible: int) -> np.ndarray:
        bg = get_bg(theme)
        draw = ImageDraw.Draw(bg)

        # terminal body
        draw.rounded_rectangle(
            [term_x, term_y, term_x + term_w, term_y + term_h],
            radius=CORNER_R, fill=p.vs_bg, outline=(60, 60, 90), width=2,
        )

        # title bar (rounded top, square bottom to join body)
        draw.rounded_rectangle(
            [term_x, term_y, term_x + term_w, term_y + BAR_H + CORNER_R],
            radius=CORNER_R, fill=p.vs_bar,
        )
        draw.rectangle(
            [term_x, term_y + BAR_H, term_x + term_w, term_y + BAR_H + CORNER_R],
            fill=p.vs_bar,
        )

        # traffic lights
        dot_y = term_y + BAR_H // 2
        for i, c in enumerate(TRAFFIC_LIGHTS):
            cx = term_x + 20 + i * 22
            draw.ellipse([cx - 6, dot_y - 6, cx + 6, dot_y + 6], fill=c)

        # title text
        tb = draw.textbbox((0, 0), title, font=sm_font)
        title_x = term_x + (term_w - (tb[2] - tb[0])) // 2
        draw.text(
            (title_x, term_y + (BAR_H - (tb[3] - tb[1])) // 2),
            title, font=sm_font, fill=(160, 160, 175),
        )

        # lines
        ly = term_y + BAR_H + TERM_PAD
        for i in range(min(n_visible, len(lines))):
            text, color = lines[i]
            draw.text((term_x + TERM_PAD + 10, ly), text, font=font, fill=color)
            ly += LINE_SPACING

        return np.array(bg)

    if not animated:
        return ImageClip(_render_frame(len(lines))).with_duration(duration)

    keyframes = [_render_frame(i) for i in range(len(lines) + 1)]

    if not lines:
        return ImageClip(keyframes[0]).with_duration(duration)

    def make_frame(t):
        n_kf = len(keyframes)
        stagger_s = 0.15
        fade_s = 0.2
        idx = min(n_kf - 2, int(t / stagger_s))
        local_t = t - idx * stagger_s
        alpha = max(0.0, min(1.0, local_t / fade_s))
        if alpha <= 0.0:
            return keyframes[idx]
        if alpha >= 1.0:
            return keyframes[idx + 1]
        return _crossfade_frames(keyframes[idx], keyframes[idx + 1], alpha)

    return VideoClip(make_frame, duration=duration).with_fps(30)


# ---------------------------------------------------------------------------
# Public: recording loaders
# ---------------------------------------------------------------------------

def load_recording(processed_dir: str, mp4_name: str, target_duration: float,
                   theme: ThemeConfig, end_time=None,
                   crop_y1: int = 580, crop_y2: int = 1340) -> VideoClip:
    """Load a terminal recording, crop to content area, composite onto theme bg."""
    W, H = theme.width, theme.height
    path = f"{processed_dir}/{mp4_name}.mp4"
    clip = VideoFileClip(path)
    if end_time is not None:
        clip = clip.subclipped(0, min(end_time, clip.duration))
    clip = clip.cropped(y1=crop_y1, y2=crop_y2)
    bg = ImageClip(np.array(get_bg(theme))).with_duration(clip.duration)
    y_pos = (H - clip.size[1]) // 2
    clip = CompositeVideoClip([bg, clip.with_position(("center", y_pos))])
    if abs(clip.duration - target_duration) > 0.05:
        factor = clip.duration / target_duration
        clip = clip.with_effects([vfx.MultiplySpeed(factor)])
    return clip.with_duration(target_duration)


def load_gui_recording(processed_dir: str, mp4_name: str, target_duration: float,
                       theme: ThemeConfig, end_time=None) -> VideoClip:
    """Load a GUI/full-screen recording, scale to canvas width, composite onto theme bg."""
    W, H = theme.width, theme.height
    path = f"{processed_dir}/{mp4_name}.mp4"
    clip = VideoFileClip(path)
    if end_time is not None:
        clip = clip.subclipped(0, min(end_time, clip.duration))
    cw, ch = clip.size
    new_h = int(W * ch / cw)
    clip = clip.resized((W, new_h))
    bg = ImageClip(np.array(get_bg(theme))).with_duration(clip.duration)
    y_pos = (H - new_h) // 2
    clip = CompositeVideoClip([bg, clip.with_position(("center", y_pos))])
    if abs(clip.duration - target_duration) > 0.05:
        factor = clip.duration / target_duration
        clip = clip.with_effects([vfx.MultiplySpeed(factor)])
    return clip.with_duration(target_duration)


# ---------------------------------------------------------------------------
# Public: push-in zoom effect
# ---------------------------------------------------------------------------

def apply_push_in(clip, zoom_end: float = 1.04) -> VideoClip:
    """Ken Burns slow zoom-in effect."""
    dur = clip.duration
    from PIL.Image import BILINEAR

    def make_frame(t):
        base = clip.get_frame(t)
        progress = t / max(dur, 0.001)
        zoom = 1.0 + (zoom_end - 1.0) * progress
        h, w = base.shape[:2]
        new_h, new_w = int(h / zoom), int(w / zoom)
        y0, x0 = (h - new_h) // 2, (w - new_w) // 2
        cropped = base[y0:y0 + new_h, x0:x0 + new_w]
        return np.array(Image.fromarray(cropped).resize((w, h), BILINEAR))

    return VideoClip(make_frame, duration=dur).with_fps(30)
