"""
oneshot.visuals.content -- general-purpose content visual types.

6 visual functions for non-dev content: quote, list, comparison,
image card, image slideshow, and user clip embedding.

All functions take a ThemeConfig and derive all colors/fonts from it.
"""

import numpy as np
from PIL import Image, ImageDraw

from moviepy import ImageClip, VideoClip, VideoFileClip, CompositeVideoClip, concatenate_videoclips
from moviepy.video.fx import CrossFadeIn

from oneshot.theme import ThemeConfig, find_font, get_bg


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _auto_font_size(draw: ImageDraw.ImageDraw, text: str, max_w: int,
                    theme: ThemeConfig, bold: bool = True,
                    lo: int = 36, hi: int = 200) -> int:
    """Binary-search largest font size where single-line text fits within max_w."""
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


# ---------------------------------------------------------------------------
# 1. Quote Card
# ---------------------------------------------------------------------------

def make_quote_card(
    quote: str,
    attribution: str,
    duration: float,
    theme: ThemeConfig,
    animated: bool = True,
) -> "VideoClip | ImageClip":
    """
    Centered quote with large decorative opening mark and right-aligned attribution.
    Animated: fade from bg-only to full render over 0.4 s.
    """
    W, H = theme.width, theme.height
    PAD_X = int(W * 0.08)
    text_w = W - PAD_X * 2

    # Measure quote at auto-size and calculate layout before drawing
    tmp_img = Image.new("RGB", (10, 10))
    tmp_draw = ImageDraw.Draw(tmp_img)
    quote_sz = _auto_font_size(tmp_draw, quote, int(W * 0.90), theme, bold=True,
                               lo=36, hi=200)

    def _render_full() -> np.ndarray:
        bg = get_bg(theme)
        draw = ImageDraw.Draw(bg)

        # Accent bars at top and bottom
        draw.rectangle([0, 0, W, 6], fill=theme.palette.accent)
        draw.rectangle([0, H - 6, W, H], fill=theme.palette.accent)

        quote_font = find_font(theme, quote_sz, bold=True)
        attr_font = find_font(theme, 36, bold=False)

        # Decorative opening quotation mark -- large, faded accent
        deco_font = find_font(theme, 150, bold=True)
        deco_char = "\u201C"  # left double quotation mark
        deco_bbox = draw.textbbox((0, 0), deco_char, font=deco_font)
        deco_h = deco_bbox[3] - deco_bbox[1]

        # Quote text bounding box (may be multi-line via textwrap)
        q_bbox = draw.textbbox((0, 0), quote, font=quote_font)
        q_w = q_bbox[2] - q_bbox[0]
        q_h = q_bbox[3] - q_bbox[1]

        # Attribution
        attr_text = f"\u2014 {attribution}"
        a_bbox = draw.textbbox((0, 0), attr_text, font=attr_font)
        a_w = a_bbox[2] - a_bbox[0]
        a_h = a_bbox[3] - a_bbox[1]

        BLOCK_GAP = 24
        block_h = deco_h + q_h + BLOCK_GAP + a_h
        y = (H - block_h) // 2

        # Decorative mark -- slightly transparent via direct alpha blend on draw
        deco_color = tuple(
            int(c * 0.55) for c in theme.palette.accent
        )
        draw.text((PAD_X, y), deco_char, font=deco_font, fill=deco_color)
        y += deco_h

        # Quote centered
        q_x = (W - q_w) // 2
        draw.text((q_x, y), quote, font=quote_font, fill=theme.palette.white)
        y += q_h + BLOCK_GAP

        # Attribution right-aligned within text area
        a_x = W - PAD_X - a_w
        draw.text((a_x, y), attr_text, font=attr_font, fill=theme.palette.vs_ln)

        return np.array(bg)

    def _render_bg_only() -> np.ndarray:
        bg = get_bg(theme)
        draw = ImageDraw.Draw(bg)
        draw.rectangle([0, 0, W, 6], fill=theme.palette.accent)
        draw.rectangle([0, H - 6, W, H], fill=theme.palette.accent)
        return np.array(bg)

    if not animated:
        return ImageClip(_render_full()).with_duration(duration)

    frame_empty = _render_bg_only()
    frame_full = _render_full()
    fade_s = 0.4

    def make_frame(t: float) -> np.ndarray:
        alpha = max(0.0, min(1.0, t / fade_s))
        if alpha <= 0.0:
            return frame_empty
        if alpha >= 1.0:
            return frame_full
        return _crossfade_frames(frame_empty, frame_full, alpha)

    return VideoClip(make_frame, duration=duration).with_fps(30)


# ---------------------------------------------------------------------------
# 2. List Card
# ---------------------------------------------------------------------------

def make_list_card(
    title: str,
    items: list[str],
    duration: float,
    theme: ThemeConfig,
    animated: bool = True,
) -> "VideoClip | ImageClip":
    """
    Numbered list with accent title. Items stagger-fade in when animated.
    Animated: N+1 keyframes with stagger_s=0.3 and fade_s=0.2.
    """
    W, H = theme.width, theme.height

    tmp_img = Image.new("RGB", (10, 10))
    tmp_draw = ImageDraw.Draw(tmp_img)
    title_sz = _auto_font_size(tmp_draw, title.upper(), int(W * 0.85),
                               theme, bold=True, lo=36, hi=200)

    MARGIN_LEFT = int(W * 0.15)
    ITEM_SPACING = 80

    def _render_frame(n_visible: int) -> np.ndarray:
        bg = get_bg(theme)
        draw = ImageDraw.Draw(bg)

        # Title
        title_font = find_font(theme, title_sz, bold=True)
        t_disp = title.upper()
        t_bbox = draw.textbbox((0, 0), t_disp, font=title_font)
        t_w = t_bbox[2] - t_bbox[0]
        t_h = t_bbox[3] - t_bbox[1]
        title_y = int(H * 0.15)
        draw.text(((W - t_w) // 2, title_y), t_disp,
                  font=title_font, fill=theme.palette.accent)

        # Items
        num_font = find_font(theme, 44, bold=True)
        text_font = find_font(theme, 38, bold=False)

        # Determine start Y -- below title with gap
        items_y = title_y + t_h + 60

        for i in range(min(n_visible, len(items))):
            prefix = f"{i + 1}."
            p_bbox = draw.textbbox((0, 0), prefix, font=num_font)
            p_w = p_bbox[2] - p_bbox[0]

            draw.text((MARGIN_LEFT, items_y), prefix,
                      font=num_font, fill=theme.palette.accent)
            draw.text((MARGIN_LEFT + p_w + 14, items_y), items[i],
                      font=text_font, fill=theme.palette.white)
            items_y += ITEM_SPACING

        return np.array(bg)

    if not animated:
        return ImageClip(_render_frame(len(items))).with_duration(duration)

    keyframes = [_render_frame(i) for i in range(len(items) + 1)]
    n_kf = len(keyframes)
    stagger_s = 0.3
    fade_s = 0.2

    def make_frame(t: float) -> np.ndarray:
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
# 3. Comparison Card
# ---------------------------------------------------------------------------

def make_comparison_card(
    left_label: str,
    right_label: str,
    left_items: list[str],
    right_items: list[str],
    duration: float,
    theme: ThemeConfig,
    animated: bool = True,
) -> "VideoClip | ImageClip":
    """
    Two-column comparison with vertical accent divider.
    Animated: 3 keyframes -- divider only, +left, +right.
    """
    W, H = theme.width, theme.height
    CENTER_X = W // 2
    DIVIDER_TOP = int(H * 0.20)
    DIVIDER_BOT = int(H * 0.80)
    COL_W = int(W * 0.45)
    LABEL_Y = int(H * 0.22)
    ITEMS_Y_START = int(H * 0.30)
    ITEM_SPACING = 60

    tmp_img = Image.new("RGB", (10, 10))
    tmp_draw = ImageDraw.Draw(tmp_img)
    label_sz = _auto_font_size(tmp_draw, max(left_label, right_label, key=len).upper(),
                               COL_W - 20, theme, bold=True, lo=36, hi=120)

    def _draw_divider(bg: Image.Image, draw: ImageDraw.ImageDraw) -> None:
        draw.rectangle(
            [CENTER_X - 1, DIVIDER_TOP, CENTER_X + 2, DIVIDER_BOT],
            fill=theme.palette.accent,
        )

    def _draw_column(draw: ImageDraw.ImageDraw, label: str, items: list[str],
                     side: str) -> None:
        """Draw label + items for one side. side='left'|'right'."""
        label_font = find_font(theme, label_sz, bold=True)
        item_font = find_font(theme, 32, bold=False)

        l_disp = label.upper()
        l_bbox = draw.textbbox((0, 0), l_disp, font=label_font)
        l_w = l_bbox[2] - l_bbox[0]

        if side == "left":
            col_center = CENTER_X // 2
        else:
            col_center = CENTER_X + CENTER_X // 2

        draw.text((col_center - l_w // 2, LABEL_Y), l_disp,
                  font=label_font, fill=theme.palette.accent)

        y = ITEMS_Y_START
        for item in items:
            i_bbox = draw.textbbox((0, 0), item, font=item_font)
            i_w = i_bbox[2] - i_bbox[0]
            draw.text((col_center - i_w // 2, y), item,
                      font=item_font, fill=theme.palette.white)
            y += ITEM_SPACING

    def _render_keyframe(show_left: bool, show_right: bool) -> np.ndarray:
        bg = get_bg(theme)
        draw = ImageDraw.Draw(bg)
        _draw_divider(bg, draw)
        if show_left:
            _draw_column(draw, left_label, left_items, "left")
        if show_right:
            _draw_column(draw, right_label, right_items, "right")
        return np.array(bg)

    if not animated:
        return ImageClip(_render_keyframe(True, True)).with_duration(duration)

    keyframes = [
        _render_keyframe(False, False),
        _render_keyframe(True, False),
        _render_keyframe(True, True),
    ]
    stagger_s = 0.4
    fade_s = 0.25

    def make_frame(t: float) -> np.ndarray:
        idx = min(1, int(t / stagger_s))
        local_t = t - idx * stagger_s
        alpha = max(0.0, min(1.0, local_t / fade_s))
        if alpha <= 0.0:
            return keyframes[idx]
        if alpha >= 1.0:
            return keyframes[idx + 1]
        return _crossfade_frames(keyframes[idx], keyframes[idx + 1], alpha)

    return VideoClip(make_frame, duration=duration).with_fps(30)


# ---------------------------------------------------------------------------
# 4. Image Card
# ---------------------------------------------------------------------------

def make_image_card(
    image_path: str,
    duration: float,
    theme: ThemeConfig,
    caption: str | None = None,
    border: bool = True,
) -> ImageClip:
    """
    Single image centered on the theme background. Optional border + caption.
    Returns a static ImageClip.
    """
    W, H = theme.width, theme.height
    MAX_W = int(W * 0.90)
    MAX_H = int(H * 0.80) if caption else int(H * 0.85)

    src = Image.open(image_path).convert("RGB")
    src_w, src_h = src.size

    # Scale to fit within MAX_W x MAX_H preserving aspect ratio
    scale = min(MAX_W / src_w, MAX_H / src_h)
    img_w = int(src_w * scale)
    img_h = int(src_h * scale)
    src = src.resize((img_w, img_h), Image.LANCZOS)

    bg = get_bg(theme)
    draw = ImageDraw.Draw(bg)

    # Vertical center -- shift up slightly if caption present
    caption_reserve = 80 if caption else 0
    img_x = (W - img_w) // 2
    img_y = (H - img_h - caption_reserve) // 2
    bg.paste(src, (img_x, img_y))

    if border:
        BORDER = 3
        draw.rectangle(
            [img_x - BORDER, img_y - BORDER,
             img_x + img_w + BORDER, img_y + img_h + BORDER],
            outline=theme.palette.accent,
            width=BORDER,
        )

    if caption:
        cap_font = find_font(theme, 28, bold=False)
        c_bbox = draw.textbbox((0, 0), caption, font=cap_font)
        c_w = c_bbox[2] - c_bbox[0]
        cap_y = img_y + img_h + 24
        draw.text(((W - c_w) // 2, cap_y), caption,
                  font=cap_font, fill=theme.palette.vs_ln)

    return ImageClip(np.array(bg)).with_duration(duration)


# ---------------------------------------------------------------------------
# 5. Image Slideshow
# ---------------------------------------------------------------------------

def make_image_slideshow(
    image_paths: list[str],
    duration: float,
    theme: ThemeConfig,
    captions: list[str] | None = None,
    transition: str = "crossfade",
) -> "VideoClip":
    """
    Even-split slideshow of images with crossfade transitions.
    transition: 'crossfade' (only supported value; ignored otherwise).
    """
    if not image_paths:
        raise ValueError("image_paths must not be empty")

    n = len(image_paths)
    dur_each = duration / n
    fade_s = 0.3

    captions = captions or [None] * n

    clips = []
    for i, (path, cap) in enumerate(zip(image_paths, captions)):
        clip = make_image_card(path, dur_each, theme, caption=cap, border=True)
        clips.append(clip)

    if transition != "crossfade" or len(clips) == 1:
        return concatenate_videoclips(clips, method="compose")

    # Crossfade: stagger starts so each clip overlaps by fade_s
    composed = []
    start = 0.0
    for i, clip in enumerate(clips):
        c = clip.with_effects([CrossFadeIn(fade_s)]) if i > 0 else clip
        composed.append(c.with_start(start))
        start += dur_each - (fade_s if i < n - 1 else 0)

    W, H = theme.width, theme.height
    return CompositeVideoClip(composed, size=(W, H)).with_duration(start)


# ---------------------------------------------------------------------------
# 6. User Clip Loader
# ---------------------------------------------------------------------------

def load_user_clip(
    clip_path: str,
    target_duration: float,
    theme: ThemeConfig,
    border: bool = True,
) -> "VideoClip":
    """
    Load a video clip, scale to fit 90% of theme width, composite on bg.
    Speed-adjusts to match target_duration when difference > 0.05 s.
    If border: draws accent rectangle around the video area.
    """
    W, H = theme.width, theme.height
    MAX_W = int(W * 0.90)

    clip = VideoFileClip(clip_path)

    # Scale to fit MAX_W preserving aspect ratio
    src_w, src_h = clip.size
    scale = MAX_W / src_w
    new_w = int(src_w * scale)
    new_h = int(src_h * scale)

    # Clamp height too
    if new_h > int(H * 0.85):
        scale = int(H * 0.85) / src_h
        new_w = int(src_w * scale)
        new_h = int(src_h * scale)

    clip = clip.resized((new_w, new_h))

    # Speed-adjust to hit target_duration
    if abs(clip.duration - target_duration) > 0.05:
        speed_factor = clip.duration / target_duration
        clip = clip.with_speed_scaled(speed_factor)

    # Background
    bg = get_bg(theme)
    bg_clip = ImageClip(np.array(bg)).with_duration(target_duration)

    vid_x = (W - new_w) // 2
    vid_y = (H - new_h) // 2
    positioned = clip.with_position((vid_x, vid_y))

    layers: list = [bg_clip, positioned]

    if border:
        # Draw accent border as a thin ImageClip overlay
        border_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        border_draw = ImageDraw.Draw(border_img)
        BORDER = 3
        border_draw.rectangle(
            [vid_x - BORDER, vid_y - BORDER,
             vid_x + new_w + BORDER, vid_y + new_h + BORDER],
            outline=theme.palette.accent + (255,),
            width=BORDER,
        )
        border_clip = ImageClip(np.array(border_img)).with_duration(target_duration)
        layers.append(border_clip)

    return CompositeVideoClip(layers, size=(W, H)).with_duration(target_duration)
