#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate Netscape cookie files for specific sites."""

from __future__ import annotations

from pathlib import Path

DOUYIN_COOKIE_NAMES = {"ttwid", "__ac_nonce", "s_v_web_id", "bd_ticket_guard_client_data"}


def _parse_netscape_lines(text: str) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            continue
        domain, _flag, _path, _secure, _expiry, name, value = parts[:7]
        rows.append((domain.lower(), name, value))
    return rows


def summarize_cookies(path: Path) -> dict:
    text = path.read_text(encoding="utf-8-sig", errors="ignore")
    rows = _parse_netscape_lines(text)
    douyin = [(d, n) for d, n, v in rows if "douyin.com" in d]
    xcom = [(d, n) for d, n, v in rows if d.endswith("x.com") or "twitter.com" in d]
    xhs = [(d, n) for d, n, v in rows if "xiaohongshu.com" in d or "xhslink.com" in d]
    youtube = [
        (d, n)
        for d, n, v in rows
        if "youtube.com" in d or "youtu.be" in d or "googlevideo.com" in d
    ]
    names = {n for _d, n, _v in rows}
    return {
        "total": len(rows),
        "douyin_count": len(douyin),
        "douyin_names": sorted({n for _d, n in douyin}),
        "x_count": len(xcom),
        "xhs_count": len(xhs),
        "youtube_count": len(youtube),
        "has_douyin_nonce": bool(DOUYIN_COOKIE_NAMES & names),
    }


def cookie_matches_platform(path: Path, platform: str) -> bool:
    summary = summarize_cookies(path)
    if platform == "douyin":
        return summary["douyin_count"] > 0
    if platform == "twitter":
        return summary["x_count"] > 0
    if platform == "xhs":
        return summary["xhs_count"] > 0
    if platform == "youtube":
        return summary["youtube_count"] > 0
    return False


def validate_douyin_cookies(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Cookie 文件不存在: {path}")

    summary = summarize_cookies(path)
    if summary["total"] == 0:
        raise ValueError(
            "Cookie 文件是空的或格式不对。\n"
            "请用 Get cookies.txt LOCALLY 在 www.douyin.com 页面导出。"
        )
    if summary["douyin_count"] == 0:
        raise ValueError(
            "Cookie 文件里没有 douyin.com 的条目。\n"
            "你可能导出了别的网站（如 x.com）。\n"
            "请打开 https://www.douyin.com 再点扩展 Export，\n"
            "保存为 cookies\\douyin_cookies.txt"
        )
