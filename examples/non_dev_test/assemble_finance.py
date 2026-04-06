#!/usr/bin/env python3
"""
Non-dev visual smoke test: "5 Money Rules for Devs" Short.

Uses ONLY core.py + content.py visual types -- zero terminal/code/recording.
No audio; validates that content visuals render and concatenate correctly.

Output: examples/non_dev_test/output/finance_test.mp4
"""
import sys, os

sys.path.insert(0, '/home/lgrossi/projects/self-funding/video-poc/.venv/lib/python3.12/site-packages')
sys.path.insert(0, '/home/lgrossi/projects/noxcraft/oneshot')

from oneshot.theme import load_preset
from oneshot.visuals.core import make_animated_hook_card, make_close_card, make_stats_card
from oneshot.visuals.content import make_quote_card, make_list_card, make_comparison_card
from oneshot.assembly import crossfade_concat, write_final

# ---------------------------------------------------------------------------
# Output path
# ---------------------------------------------------------------------------

_HERE   = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(_HERE, 'output')
OUT     = os.path.join(OUT_DIR, 'finance_test.mp4')

os.makedirs(OUT_DIR, exist_ok=True)


def build():
    theme = load_preset("dracula")
    p = theme.palette

    print("Building finance_test (content.py visuals only)...\n")
    segments = []

    # 1. Hook card: animated staggered title
    print("  1/6: hook [make_animated_hook_card]")
    seg = make_animated_hook_card(["5 MONEY RULES", "FOR DEVS"], 4.0, theme)
    segments.append(seg)

    # 2. Quote card
    print("  2/6: quote [make_quote_card]")
    seg = make_quote_card("Pay yourself first.", "George S. Clason", 7.0, theme)
    segments.append(seg)

    # 3. List card: the 50/30/20 rule
    print("  3/6: list [make_list_card]")
    seg = make_list_card(
        "THE 50/30/20 RULE",
        ["50% for needs", "30% for wants", "20% for savings"],
        7.0,
        theme,
    )
    segments.append(seg)

    # 4. Stats card: compound growth numbers
    print("  4/6: stats [make_stats_card]")
    seg = make_stats_card(
        [
            ("$47,000", "in 20 years", p.accent),
            ("$100/mo", "starting today", p.c_fn),
        ],
        6.0,
        theme,
    )
    segments.append(seg)

    # 5. Comparison card: savings account vs index fund
    print("  5/6: comparison [make_comparison_card]")
    seg = make_comparison_card(
        "SAVINGS ACCOUNT",
        "INDEX FUND",
        ["0.5% APY", "$6,100 in 10yr"],
        ["~10% avg", "$18,700 in 10yr"],
        7.0,
        theme,
    )
    segments.append(seg)

    # 6. Close card
    print("  6/6: close [make_close_card]")
    seg = make_close_card(["START TODAY"], 4.0, theme)
    segments.append(seg)

    print("\nConcatenating with crossfades...")
    final = crossfade_concat(segments)
    print(f"Total duration: {final.duration:.1f}s")

    write_final(final, OUT)


if __name__ == "__main__":
    build()
