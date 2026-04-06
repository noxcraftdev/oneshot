#!/usr/bin/env python3
"""
Assembly: Wired E5 -- cache-wake episode, rewritten with the oneshot explicit API.

Port of:
  /home/lgrossi/projects/self-funding/video-poc/content/wired-e5-cache-wake/assemble_v3.py

All visuals come from oneshot.visuals.core and oneshot.visuals.dev.
No direct imports from nox_kit.
"""
import sys, os

sys.path.insert(0, '/home/lgrossi/projects/self-funding/video-poc/.venv/lib/python3.12/site-packages')
sys.path.insert(0, '/home/lgrossi/projects/noxcraft/oneshot')

from oneshot.config import load_config
from oneshot.visuals.core import make_animated_hook_card, make_close_card, make_stats_card
from oneshot.visuals.dev import make_terminal_card, make_code_reveal, load_recording, apply_push_in
from oneshot.assembly import load_audio, crossfade_concat, add_background_music, write_final

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_HERE   = os.path.dirname(os.path.abspath(__file__))
CONFIG  = os.path.join(_HERE, 'oneshot.toml')
AUDIO   = '/home/lgrossi/projects/self-funding/video-poc/audio'
PROC    = '/home/lgrossi/projects/self-funding/video-poc/processed/e5'
OUT_DIR = os.path.join(_HERE, 'output')
OUT     = os.path.join(OUT_DIR, 'e5_oneshot.mp4')
SLUG    = 'wired-e5'

os.makedirs(OUT_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# Code snippet for the timing-problem segment
# ---------------------------------------------------------------------------

COMPACT_CODE = """\
# You wake up. Resume the session.
# Cache TTL expired overnight.
# Every agent context: full cache write.

resume_cost = agents * context_tokens * WRITE_PRICE
# write price = 12x read price

# THEN you run /compact ...
# Too late. The writes already happened.
"""

# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def build():
    config = load_config(CONFIG)
    theme  = config.theme

    print("Building E5 (oneshot API)...\n")
    segments = []

    # 1. hook_title: animated staggered ALL CAPS lines
    audio, dur = load_audio(AUDIO, SLUG, 'hook_title')
    print(f"  hook_title: {dur:.2f}s [animated_hook_card]")
    video = make_animated_hook_card(
        ["stale", "session", "sleeping", "agents", "Nox Craft"],
        dur,
        theme,
        accent_lines={0, 2},
    )
    segments.append(video.with_audio(audio))

    # 2. the_mechanism: fake terminal showing cache expiry on resume
    audio, dur = load_audio(AUDIO, SLUG, 'the_mechanism')
    print(f"  the_mechanism: {dur:.2f}s [terminal_card]")
    p = theme.palette
    video = make_terminal_card(
        "claude-session",
        [
            ("$ claude --resume overnight-project", p.white),
            ("", p.vs_ln),
            ("Resuming session...", p.accent),
            ("  agent-1: cache MISS  \u2192 full write", p.c_kw),
            ("  agent-2: cache MISS  \u2192 full write", p.c_kw),
            ("  agent-3: cache MISS  \u2192 full write", p.c_kw),
            ("", p.vs_ln),
            ("Cache TTL expired. Writing 2.4M tokens.", p.c_str),
        ],
        dur,
        theme,
    )
    segments.append(video.with_audio(audio))

    # 3. the_scale: big "12x" stats card
    audio, dur = load_audio(AUDIO, SLUG, 'the_scale')
    print(f"  the_scale: {dur:.2f}s [stats_card]")
    video = make_stats_card(
        [
            ("12x", "cache writes vs reads", p.accent),
            ("5", "sleeping agents", p.c_kw),
        ],
        dur,
        theme,
    )
    segments.append(video.with_audio(audio))

    # 4. what_fails: VS Code code reveal showing the timing problem
    audio, dur = load_audio(AUDIO, SLUG, 'what_fails')
    print(f"  what_fails: {dur:.2f}s [code_reveal]")
    video = make_code_reveal(
        COMPACT_CODE,
        "cache-timing.py",
        dur,
        theme,
        paste_lines={0, 1, 2},
    )
    segments.append(video.with_audio(audio))

    # 5. the_fix: real asciinema recording with push-in zoom
    audio, dur = load_audio(AUDIO, SLUG, 'the_fix')
    print(f"  the_fix: {dur:.2f}s [recording + push_in]")
    video = load_recording(PROC, '01-the-fix', dur, theme)
    video = apply_push_in(video, zoom_end=1.04)
    segments.append(video.with_audio(audio))

    # 6. close_title: fixed-size close card with attribution
    audio, dur = load_audio(AUDIO, SLUG, 'close_title')
    print(f"  close_title: {dur:.2f}s [close_card]")
    video = make_close_card(
        ["/compact", "before you close"],
        dur,
        theme,
        accent_lines={0},
    )
    segments.append(video.with_audio(audio))

    print("\nConcatenating with crossfades...")
    final = crossfade_concat(segments)
    print(f"Total: {final.duration:.1f}s")

    print("Adding background music...")
    final = add_background_music(final)

    write_final(final, OUT)


if __name__ == "__main__":
    build()
