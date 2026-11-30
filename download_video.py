#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CLI entry - xiaohongshu video download (learning).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from download_core import DEFAULT_PROXY, DEFAULT_URL, check_yt_dlp, download_with_yt_dlp


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Video download (learning)")
    parser.add_argument("url", nargs="?", default=DEFAULT_URL, help="Video URL or share text")
    parser.add_argument("--cookies", type=Path, default=None, help="Optional cookies.txt")
    parser.add_argument(
        "--proxy",
        default=DEFAULT_PROXY,
        help=f"HTTP proxy (default: {DEFAULT_PROXY}). Use empty string for direct.",
    )
    parser.add_argument("--no-proxy", action="store_true", help="Disable proxy")
    return parser.parse_args()


def main() -> int:
    if not check_yt_dlp():
        print("yt-dlp not installed. Run: pip install yt-dlp requests")
        return 1

    args = parse_args()
    proxy = None if args.no_proxy else (args.proxy.strip() or None)
    try:
        download_with_yt_dlp(args.url, args.cookies, proxy=proxy)
        print("\nOpen the downloads folder to view the file.")
        return 0
    except Exception as exc:
        print("\nDownload failed:", exc, file=sys.stderr)
        print("\nTips:")
        print("  1. xsec_token expired - copy a fresh share link from Xiaohongshu")
        print("  2. Login required - use --cookies cookies.txt")
        print("  3. Old yt-dlp - pip install -U yt-dlp")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
