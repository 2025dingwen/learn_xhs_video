#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Detect video platform and apply per-site defaults."""

from __future__ import annotations

import re
from enum import Enum
from urllib.parse import urlparse

from settings import DEFAULT_PROXY


class Platform(str, Enum):
    DOUYIN = "douyin"
    TWITTER = "twitter"
    XHS = "xhs"
    BILIBILI = "bilibili"
    YOUTUBE = "youtube"
    INSTAGRAM = "instagram"
    OTHER = "other"


PLATFORM_LABELS: dict[Platform, str] = {
    Platform.DOUYIN: "抖音",
    Platform.TWITTER: "推特/X",
    Platform.XHS: "小红书",
    Platform.BILIBILI: "哔哩哔哩",
    Platform.YOUTUBE: "YouTube",
    Platform.INSTAGRAM: "Instagram",
    Platform.OTHER: "其他",
}

_TEXT_HINTS: tuple[tuple[re.Pattern[str], Platform], ...] = (
    (re.compile(r"douyin\.com|iesdouyin\.com|v\.douyin\.com", re.I), Platform.DOUYIN),
    (re.compile(r"(?:twitter|x)\.com", re.I), Platform.TWITTER),
    (re.compile(r"xiaohongshu\.com|xhslink\.com", re.I), Platform.XHS),
    (re.compile(r"bilibili\.com|b23\.tv", re.I), Platform.BILIBILI),
    (re.compile(r"youtube\.com|youtu\.be", re.I), Platform.YOUTUBE),
    (re.compile(r"instagram\.com|instagr\.am", re.I), Platform.INSTAGRAM),
)


def detect_platform(url: str) -> Platform:
    host = urlparse(url).netloc.lower()
    if "douyin.com" in host or "iesdouyin.com" in host:
        return Platform.DOUYIN
    if "twitter.com" in host or host == "x.com" or host.endswith(".x.com"):
        return Platform.TWITTER
    if "xiaohongshu.com" in host or "xhslink.com" in host:
        return Platform.XHS
    if "bilibili.com" in host or host == "b23.tv" or host.endswith(".b23.tv"):
        return Platform.BILIBILI
    if "youtube.com" in host or "youtu.be" in host:
        return Platform.YOUTUBE
    if "instagram.com" in host or host == "instagr.am":
        return Platform.INSTAGRAM
    return Platform.OTHER


def detect_platform_from_text(text: str) -> Platform | None:
    raw = text.strip()
    if not raw:
        return None
    for pattern, platform in _TEXT_HINTS:
        if pattern.search(raw):
            return platform
    url_match = re.search(r"https?://\S+", raw)
    if url_match:
        return detect_platform(url_match.group(0).rstrip(".,;，。）)】"))
    return None


def platform_label(platform: Platform) -> str:
    return PLATFORM_LABELS.get(platform, "未知")


def platform_needs_cookies(platform: Platform) -> bool:
    return platform in (Platform.DOUYIN, Platform.TWITTER, Platform.INSTAGRAM)


def platform_auto_proxy(platform: Platform) -> str | None:
    if platform in (Platform.TWITTER, Platform.YOUTUBE, Platform.INSTAGRAM):
        return DEFAULT_PROXY
    return None


def describe_auto_settings(platform: Platform) -> str:
    proxy = platform_auto_proxy(platform)
    parts = [platform_label(platform)]
    if platform_needs_cookies(platform):
        parts.append("Cookie 自动")
    elif platform == Platform.YOUTUBE:
        parts.append("JS 运行时 + 代理")
    elif platform == Platform.INSTAGRAM:
        parts.append("帖子图片浏览器登录态 + 代理")
    else:
        parts.append("Cookie 通常不需要")
    parts.append(f"{'代理' if proxy else '直连'}")
    return " · ".join(parts)


def preview_from_text(text: str) -> str:
    platform = detect_platform_from_text(text)
    if platform is None:
        return "粘贴链接后自动识别平台、Cookie 和代理"
    return f"将使用: {describe_auto_settings(platform)}"
