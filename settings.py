#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared paths and defaults (no heavy imports)."""

from pathlib import Path

DEFAULT_URL = (
    "https://www.xiaohongshu.com/discovery/item/6a09bb4c000000003601848b"
    "?source=webshare&xhsshare=pc_web"
    "&xsec_token=ABVW3YjzPVJ5OJwKiZ4epdUmCG_usDu7YfFJbnF-OuS-A="
    "&xsec_source=pc_share"
)

ROOT_DIR = Path(__file__).resolve().parent
DOWNLOAD_DIR = ROOT_DIR / "downloads"
COOKIES_DIR = ROOT_DIR / "cookies"
DEFAULT_X_COOKIES = COOKIES_DIR / "x_cookies.txt"
DEFAULT_DOUYIN_COOKIES = COOKIES_DIR / "douyin_cookies.txt"
DEFAULT_DOUYIN_COOKIES_ALT = COOKIES_DIR / "www.douyin.com_cookies.txt"
DEFAULT_DOUYIN_AUTO_COOKIES = COOKIES_DIR / "douyin_auto.txt"
DEFAULT_X_AUTO_COOKIES = COOKIES_DIR / "x_auto.txt"
DEFAULT_XHS_AUTO_COOKIES = COOKIES_DIR / "xhs_auto.txt"
DEFAULT_YOUTUBE_AUTO_COOKIES = COOKIES_DIR / "youtube_auto.txt"
DEFAULT_COOKIES = COOKIES_DIR / "cookies.txt"
DEFAULT_PROXY = "http://127.0.0.1:7890"
