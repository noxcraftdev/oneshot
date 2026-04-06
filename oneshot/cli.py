"""
CLI entry point for oneshot-ai.

Commands:
  oneshot --version
  oneshot init [dir]
  oneshot voice <config> --slug SLUG --segments-file FILE
  oneshot publish <video> --config CONFIG --title TITLE [options]
"""

from __future__ import annotations

import argparse
import json
import sys
from importlib.metadata import version, PackageNotFoundError


def _version_string() -> str:
    try:
        return version("oneshot-ai")
    except PackageNotFoundError:
        return "0.1.0"


def _cmd_init(args: argparse.Namespace) -> None:
    from .scaffold import init
    init(args.dir)


def _cmd_voice(args: argparse.Namespace) -> None:
    from .config import load_config
    from .voice import generate_audio

    cfg = load_config(args.config)

    with open(args.segments_file) as fh:
        raw = json.load(fh)

    # Accept either [[name, text], ...] or [{"name": ..., "text": ...}, ...]
    if raw and isinstance(raw[0], list):
        segments: list[tuple[str, str]] = [tuple(item) for item in raw]  # type: ignore[misc]
    else:
        segments = [(item["name"], item["text"]) for item in raw]

    audio_dir = str(args.audio_dir) if args.audio_dir else "audio"
    generate_audio(segments, audio_dir, args.slug, cfg.voice)


def _cmd_publish(args: argparse.Namespace) -> None:
    from .config import load_config
    from .publish import YouTubePublisher
    import os

    cfg = load_config(args.config)
    project_root = os.path.dirname(os.path.abspath(args.config))

    publisher = YouTubePublisher(cfg.distribution.youtube, project_root)

    tags = args.tags.split(",") if args.tags else cfg.distribution.youtube.tags
    description = args.description or ""

    video_id = publisher.upload(
        video_path=args.video,
        title=args.title,
        description=description,
        tags=tags,
        slug=args.slug,
        publish_at=args.publish_at,
    )
    print(f"Published: https://youtu.be/{video_id}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="oneshot",
        description="oneshot-ai: composable video content toolkit",
    )
    parser.add_argument(
        "--version", action="version", version=f"oneshot-ai {_version_string()}"
    )

    sub = parser.add_subparsers(dest="command", metavar="command")

    # -- init --
    p_init = sub.add_parser("init", help="Scaffold a new oneshot project")
    p_init.add_argument(
        "dir",
        nargs="?",
        default=None,
        metavar="DIR",
        help="Directory to initialize (default: current directory)",
    )

    # -- voice --
    p_voice = sub.add_parser("voice", help="Generate audio for a segments file")
    p_voice.add_argument("config", metavar="CONFIG", help="Path to oneshot.toml")
    p_voice.add_argument("--slug", required=True, help="Episode slug prefix for output files")
    p_voice.add_argument(
        "--segments-file",
        required=True,
        metavar="FILE",
        help='JSON file with segments: [[name, text], ...] or [{"name":..., "text":...}, ...]',
    )
    p_voice.add_argument(
        "--audio-dir",
        default=None,
        metavar="DIR",
        help="Output directory for audio files (default: audio/)",
    )

    # -- publish --
    p_pub = sub.add_parser("publish", help="Upload a video to YouTube")
    p_pub.add_argument("video", metavar="VIDEO", help="Path to the video file")
    p_pub.add_argument("--config", required=True, metavar="CONFIG", help="Path to oneshot.toml")
    p_pub.add_argument("--title", required=True, help="Video title")
    p_pub.add_argument("--description", default="", help="Video description")
    p_pub.add_argument(
        "--tags",
        default=None,
        help="Comma-separated tags (overrides config tags)",
    )
    p_pub.add_argument("--slug", default=None, help="Episode slug for published.json tracking")
    p_pub.add_argument(
        "--publish-at",
        default=None,
        metavar="DATETIME",
        help="Schedule publish time (ISO 8601, e.g. 2026-04-10T18:00:00Z)",
    )

    return parser


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    if args.command == "init":
        _cmd_init(args)
    elif args.command == "voice":
        _cmd_voice(args)
    elif args.command == "publish":
        _cmd_publish(args)
    else:
        parser.print_help()
        sys.exit(1)
