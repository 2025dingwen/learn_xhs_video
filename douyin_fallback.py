#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Douyin download fallback when yt-dlp's API extractor is blocked.

yt-dlp DouyinIE calls /aweme/v1/web/aweme/detail/ which needs a_bogus
signatures Douyin now requires. This module parses embedded page JSON instead.
"""

from __future__ import annotations

import http.cookiejar
import json
import re
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlparse

import requests

LogFn = Callable[[str], None]
ProgressFn = Callable[[dict], None]

PC_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Version/17.0 Mobile/15E148 Safari/604.1"
)

_VIDEO_ID_RE = re.compile(r"/(?:video|note|share/video|share/note)/(\d{10,})")
_QUERY_ID_KEYS = ("modal_id", "aweme_id", "item_id")
_RENDER_DATA_RE = re.compile(
    r'<script[^>]+id=["\']RENDER_DATA["\'][^>]*>([^<]+)</script>',
    re.IGNORECASE,
)
_ROUTER_DATA_RE = re.compile(
    r"window\._ROUTER_DATA\s*=\s*(.*?)</script>",
    re.DOTALL | re.IGNORECASE,
)
_UNSAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _sanitize_filename(name: str, fallback: str = "douyin_video") -> str:
    cleaned = _UNSAFE_FILENAME_RE.sub("_", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return (cleaned[:120] or fallback)


def _session_from_cookies(cookies_file: Path) -> requests.Session:
    session = requests.Session()
    jar = http.cookiejar.MozillaCookieJar(str(cookies_file))
    jar.load(ignore_discard=True, ignore_expires=True)
    for cookie in jar:
        session.cookies.set(
            cookie.name,
            cookie.value,
            domain=cookie.domain,
            path=cookie.path,
        )
    return session


def _video_id_from_url(url: str) -> str | None:
    match = _VIDEO_ID_RE.search(url)
    if match:
        return match.group(1)
    try:
        query = parse_qs(urlparse(url).query)
    except ValueError:
        return None
    for key in _QUERY_ID_KEYS:
        for value in query.get(key) or []:
            if value.isdigit() and len(value) >= 10:
                return value
    return None


def _resolve_video_id(url: str, session: requests.Session, log: LogFn) -> tuple[str, str]:
    video_id = _video_id_from_url(url)
    if video_id:
        return f"https://www.douyin.com/video/{video_id}", video_id

    log("正在解析抖音短链接...")
    resp = session.get(
        url,
        allow_redirects=True,
        timeout=30,
        headers={"User-Agent": MOBILE_UA, "Referer": "https://www.douyin.com/"},
    )
    resp.raise_for_status()
    video_id = _video_id_from_url(resp.url)
    if not video_id:
        raise ValueError(f"无法从链接解析视频 ID: {resp.url}")
    return f"https://www.douyin.com/video/{video_id}", video_id


def _parse_render_data(html: str) -> dict[str, Any] | None:
    match = _RENDER_DATA_RE.search(html)
    if not match:
        return None
    try:
        return json.loads(unquote(match.group(1)))
    except json.JSONDecodeError:
        return None


def _parse_router_data(html: str) -> dict[str, Any] | None:
    match = _ROUTER_DATA_RE.search(html)
    if not match:
        return None
    try:
        return json.loads(match.group(1).strip())
    except json.JSONDecodeError:
        return None


def _play_api_from_html(html: str) -> str | None:
    match = re.search(r'"playApi"\s*:\s*"([^"]+)"', html)
    if not match:
        return None
    url = match.group(1).replace("\\u002F", "/").replace("\\/", "/")
    if url.startswith("http"):
        return url.replace("playwm", "play")
    if url.startswith("//"):
        return ("https:" + url).replace("playwm", "play")
    return None


def _extract_from_router(data: dict[str, Any], video_id: str) -> dict[str, Any] | None:
    loader = data.get("loaderData") or data.get("loader_data")
    if isinstance(loader, dict):
        for key, value in loader.items():
            if not isinstance(value, dict):
                continue
            if "video" not in key.lower() and "note" not in key.lower():
                continue
            res = value.get("videoInfoRes") or value.get("video_info_res") or value
            if isinstance(res, dict):
                items = res.get("item_list") or res.get("itemList") or []
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, dict) and _play_url_from_detail(item):
                            item_id = str(item.get("aweme_id") or item.get("awemeId") or "")
                            if not item_id or item_id == video_id:
                                return item
    return None


def _walk_aweme_detail(obj: Any, video_id: str) -> dict[str, Any] | None:
    if isinstance(obj, dict):
        video = obj.get("video")
        if isinstance(video, dict) and _play_url_from_detail(obj):
            item_id = str(obj.get("aweme_id") or obj.get("awemeId") or "")
            if not item_id or item_id == video_id:
                return obj

        for key in ("aweme_detail", "awemeDetail", "detail"):
            nested = obj.get(key)
            if isinstance(nested, dict):
                found = _walk_aweme_detail(nested, video_id)
                if found:
                    return found

        for key in ("item_list", "itemList", "aweme_list", "awemeList"):
            nested = obj.get(key)
            if isinstance(nested, list):
                for item in nested:
                    if isinstance(item, dict):
                        found = _walk_aweme_detail(item, video_id)
                        if found:
                            return found

        for value in obj.values():
            found = _walk_aweme_detail(value, video_id)
            if found:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = _walk_aweme_detail(item, video_id)
            if found:
                return found
    return None


def _pick_url(urls: list[Any]) -> str | None:
    for item in urls:
        if isinstance(item, dict):
            url = item.get("src") or item.get("url")
        else:
            url = str(item)
        if not url:
            continue
        if url.startswith("//"):
            url = "https:" + url
        if url.startswith("http"):
            return url.replace("playwm", "play")
    return None


def _play_url_from_detail(detail: dict[str, Any]) -> str | None:
    video = detail.get("video")
    if not isinstance(video, dict):
        return None

    for key in ("play_addr", "playAddr", "download_addr", "downloadAddr"):
        addr = video.get(key)
        if isinstance(addr, dict):
            urls = addr.get("url_list") or addr.get("urlList") or []
            picked = _pick_url(urls)
            if picked:
                return picked
        elif isinstance(addr, list):
            picked = _pick_url(addr)
            if picked:
                return picked

    for key in ("playApi", "play_api"):
        api = video.get(key)
        if isinstance(api, str) and api.startswith("http"):
            return api.replace("\\u002F", "/").replace("playwm", "play")
    return None


def _title_from_detail(detail: dict[str, Any], video_id: str) -> str:
    for key in ("desc", "title", "share_info", "shareInfo"):
        value = detail.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, dict):
            for sub in ("share_title", "shareTitle", "title"):
                sub_val = value.get(sub)
                if isinstance(sub_val, str) and sub_val.strip():
                    return sub_val.strip()
    return f"douyin_{video_id}"


def _fetch_page(
    session: requests.Session,
    page_url: str,
    *,
    user_agent: str,
    referer: str,
) -> str:
    resp = session.get(
        page_url,
        timeout=30,
        headers={
            "User-Agent": user_agent,
            "Referer": referer,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
    )
    resp.raise_for_status()
    return resp.text


def _extract_from_pages(
    session: requests.Session,
    video_id: str,
    log: LogFn,
) -> tuple[dict[str, Any], str]:
    candidates = [
        (
            f"https://www.douyin.com/video/{video_id}",
            PC_UA,
            "https://www.douyin.com/",
            "PC 视频页",
        ),
        (
            f"https://www.douyin.com/discover?modal_id={video_id}",
            PC_UA,
            "https://www.douyin.com/",
            "PC discover 页",
        ),
        (
            f"https://www.iesdouyin.com/share/video/{video_id}/",
            MOBILE_UA,
            "https://www.douyin.com/",
            "iesdouyin 分享页",
        ),
    ]

    last_html = ""
    for page_url, ua, referer, label in candidates:
        log(f"尝试解析: {label}")
        try:
            html = _fetch_page(session, page_url, user_agent=ua, referer=referer)
        except requests.RequestException as exc:
            log(f"  请求失败: {exc}")
            continue

        last_html = html
        for parser_name, data in (
            ("RENDER_DATA", _parse_render_data(html)),
            ("_ROUTER_DATA", _parse_router_data(html)),
        ):
            if not data:
                continue
            detail = None
            if parser_name == "_ROUTER_DATA":
                detail = _extract_from_router(data, video_id)
            if not detail:
                detail = _walk_aweme_detail(data, video_id)
            if not detail:
                continue
            play_url = _play_url_from_detail(detail)
            if play_url:
                log(f"  命中 {parser_name}")
                return detail, play_url

        if "RENDER_DATA" in html or "playAddr" in html or video_id in html:
            log(f"  页面已加载但未找到可播放地址（{label}）")
            play_api = _play_api_from_html(html)
            if play_api:
                log("  命中 HTML playApi 字段")
                return {"desc": f"douyin_{video_id}", "video": {"playApi": play_api}}, play_api

    snippet = last_html[:500].replace("\n", " ")
    raise RuntimeError(
        "网页解析失败：页面里没有可用的视频地址。\n"
        "请确认：\n"
        "  1. 浏览器里该视频能正常播放\n"
        "  2. 刚在 douyin.com 重新导出 Cookie\n"
        "  3. 使用直连（不要代理）\n"
        f"调试: 末次页面片段 {snippet[:200]}..."
    )


def _download_file(
    session: requests.Session,
    url: str,
    dest: Path,
    log: LogFn,
    progress: ProgressFn | None,
) -> None:
    log(f"开始下载文件: {dest.name}")
    with session.get(
        url,
        stream=True,
        timeout=120,
        headers={"User-Agent": PC_UA, "Referer": "https://www.douyin.com/"},
    ) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("Content-Length") or 0)
        downloaded = 0
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("wb") as handle:
            for chunk in resp.iter_content(chunk_size=256 * 1024):
                if not chunk:
                    continue
                handle.write(chunk)
                downloaded += len(chunk)
                if progress is not None:
                    payload: dict[str, Any] = {
                        "status": "downloading",
                        "downloaded_bytes": downloaded,
                    }
                    if total:
                        payload["total_bytes"] = total
                    progress(payload)
    if progress is not None:
        progress({"status": "finished", "filename": str(dest)})


def download_douyin_video(
    url: str,
    cookies_file: Path,
    *,
    output_dir: Path,
    log: LogFn = print,
    progress: ProgressFn | None = None,
) -> dict[str, Any]:
    if not cookies_file.is_file():
        raise FileNotFoundError(f"Cookie 文件不存在: {cookies_file}")

    session = _session_from_cookies(cookies_file)
    page_url, video_id = _resolve_video_id(url.strip(), session, log)
    log(f"视频 ID: {video_id}")

    detail, play_url = _extract_from_pages(session, video_id, log)
    title = _sanitize_filename(_title_from_detail(detail, video_id), f"douyin_{video_id}")
    dest = output_dir / f"{title}.mp4"

    if dest.exists():
        stem, suffix = dest.stem, dest.suffix
        index = 2
        while dest.exists():
            dest = output_dir / f"{stem}_{index}{suffix}"
            index += 1

    log(f"标题: {title}")
    log(f"播放地址已解析")
    _download_file(session, play_url, dest, log, progress)
    log(f"文件已写入: {dest}")
    return {
        "id": video_id,
        "title": title,
        "ext": "mp4",
        "filename": str(dest),
        "url": page_url,
    }
