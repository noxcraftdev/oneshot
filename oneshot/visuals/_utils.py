"""
oneshot.visuals._utils -- shared rendering utilities used across visual modules.
"""

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy import VideoClip

from ..theme import ThemeConfig, find_font

# Shared scratch surface for font measurement -- avoids creating throwaway images
_SCRATCH_IMG = Image.new("RGB", (10, 10))
_SCRATCH_DRAW = ImageDraw.Draw(_SCRATCH_IMG)


def _auto_font_size(draw: ImageDraw.ImageDraw, text: str, max_w: int,
                    theme: ThemeConfig, bold: bool = True,
                    lo: int = 36, hi: int = 400) -> int:
    """Binary-search the largest pt size where *text* fits within max_w pixels."""
    while lo < hi - 1:
        mid = (lo + hi) // 2
        font = find_font(theme, mid, bold=bold)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_w:
            lo = mid
        else:
            hi = mid
    return lo


def _crossfade_frames(frame_a: np.ndarray, frame_b: np.ndarray,
                      alpha: float) -> np.ndarray:
    a = frame_a.astype(np.float32)
    b = frame_b.astype(np.float32)
    return ((1.0 - alpha) * a + alpha * b).astype(np.uint8)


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
        return _crossfade_frames(keyframes[idx], keyframes[idx + 1], alpha)

    return VideoClip(make_frame, duration=duration).with_fps(30)


def _draw_accent_bars(draw: ImageDraw.ImageDraw, W: int, H: int,
                      accent_color) -> None:
    """Draw the standard 6px top and bottom accent bars."""
    draw.rectangle([0, 0, W, 6], fill=accent_color)
    draw.rectangle([0, H - 6, W, H], fill=accent_color)
