#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download core shared by CLI and GUI."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from cookie_convert import ensure_netscape_cookie_file
from cookies_validator import (
    cookie_matches_platform,
    summarize_cookies,
    validate_douyin_cookies,
)
from site_detect import (
    Platform,
    describe_auto_settings,
    detect_platform,
    platform_auto_proxy,
    platform_label,
)
from settings import (
    COOKIES_DIR,
    DEFAULT_DOUYIN_AUTO_COOKIES,
    DEFAULT_PROXY,
    DEFAULT_URL,
    DEFAULT_X_AUTO_COOKIES,
    DEFAULT_XHS_AUTO_COOKIES,
    DEFAULT_YOUTUBE_AUTO_COOKIES,
    DOWNLOAD_DIR,
)

_XHS_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:xiaohongshu\.com|xhslink\.com)/[^\s\]}>\u4e00-\u9fff\【\】]+",
    re.IGNORECASE,
)
_DOUYIN_URL_RE = re.compile(
    r"https?://(?:v\.douyin\.com|www\.douyin\.com|www\.iesdouyin\.com)/[^\s\]}>\u4e00-\u9fff\【\】]+",
    re.IGNORECASE,
)


def extract_media_url(text: str) -> str:
    raw = text.strip()
    if not raw:
        raise ValueError("链接不能为空")

    matches = _XHS_URL_RE.findall(raw)
    if matches:
        return max(matches, key=len).rstrip(".,;，。）)】")

    douyin_matches = _DOUYIN_URL_RE.findall(raw)
    if douyin_matches:
        return max(douyin_matches, key=len).rstrip(".,;，。）)】")

    fallback = re.search(r"https?://\S+", raw)
    if fallback:
        return fallback.group(0).rstrip(".,;，。）)】")

    if raw.startswith("http://") or raw.startswith("https://"):
        return raw.split()[0].rstrip(".,;，。）)】")

    raise ValueError(
        "未找到有效的视频链接。\n"
        "请粘贴包含 https://... 的分享内容（小红书 / 抖音 / B站 / YouTube / 推特 等）。"
    )


extract_xhs_url = extract_media_url

LogFn = Callable[[str], None]
ProgressFn = Callable[[dict], None]


def check_yt_dlp() -> bool:
    try:
        import yt_dlp  # noqa: F401
        return True
    except ImportError:
        return False


class _YtdlpLogger:
    def __init__(self, log: LogFn) -> None:
        self._log = log

    def debug(self, msg: str) -> None:
        if msg.strip():
            self._log(msg)

    def info(self, msg: str) -> None:
        self._log(msg)

    def warning(self, msg: str) -> None:
        self._log(f"[警告] {msg}")

    def error(self, msg: str) -> None:
        self._log(f"[错误] {msg}")


def _referer_for_platform(platform: Platform) -> str:
    return {
        Platform.YOUTUBE: "https://www.youtube.com/",
        Platform.TWITTER: "https://x.com/",
        Platform.XHS: "https://www.xiaohongshu.com/",
        Platform.DOUYIN: "https://www.douyin.com/",
        Platform.BILIBILI: "https://www.bilibili.com/",
    }.get(platform, "https://www.google.com/")


def _js_runtimes() -> dict:
    """Enable JS runtimes for YouTube EJS challenges.

    yt-dlp defaults to Deno only. Many Windows setups have Node instead,
    and without a runtime media URLs often fail with HTTP 403.
    Unavailable runtimes are ignored by yt-dlp.
    """
    return {
        "deno": {},
        "node": {},
        "bun": {},
        "quickjs": {},
    }


def _normalize_auto_browser(value: str | None) -> str | None:
    if not value:
        return "auto"
    choice = value.strip().lower()
    if choice in ("", "auto", "自动", "自动(推荐)", "自动（推荐）"):
        return "auto"
    if choice in ("none", "不使用", "no", "off"):
        return None
    if choice in ("chrome", "edge", "firefox"):
        return choice
    return "auto"


def _log_cookie_summary(path: Path, platform: Platform, log: LogFn) -> None:
    try:
        summary = summarize_cookies(path)
        if platform == Platform.DOUYIN:
            log(
                f"Cookie 统计: 共 {summary['total']} 条, "
                f"douyin.com {summary['douyin_count']} 条"
            )
        elif platform == Platform.TWITTER:
            log(f"Cookie 统计: 共 {summary['total']} 条, x.com {summary['x_count']} 条")
        elif platform == Platform.XHS:
            log(f"Cookie 统计: 共 {summary['total']} 条, 小红书 {summary['xhs_count']} 条")
        elif platform == Platform.YOUTUBE:
            log(
                f"Cookie 统计: 共 {summary['total']} 条, "
                f"youtube {summary['youtube_count']} 条"
            )
        else:
            log(f"Cookie 统计: 共 {summary['total']} 条")
    except OSError:
        pass


def _auto_browser_cookie_file(
    platform: Platform,
    auto_browser: str | None,
    log: LogFn,
    *,
    force_refresh: bool = False,
) -> Path | None:
    mode = _normalize_auto_browser(auto_browser)
    if mode is None:
        return None

    browser = None if mode == "auto" else mode
    COOKIES_DIR.mkdir(parents=True, exist_ok=True)

    from browser_cookies import (
        get_douyin_cookies,
        get_x_cookies,
        get_xhs_cookies,
        get_youtube_cookies,
    )

    try:
        if platform == Platform.DOUYIN:
            return get_douyin_cookies(
                DEFAULT_DOUYIN_AUTO_COOKIES,
                browser=browser,
                force_refresh=force_refresh,
                log=log,
            )
        if platform == Platform.TWITTER:
            return get_x_cookies(
                DEFAULT_X_AUTO_COOKIES,
                browser=browser,
                force_refresh=force_refresh,
                log=log,
            )
        if platform == Platform.XHS:
            return get_xhs_cookies(
                DEFAULT_XHS_AUTO_COOKIES,
                browser=browser,
                force_refresh=force_refresh,
                log=log,
            )
        if platform == Platform.YOUTUBE:
            return get_youtube_cookies(
                DEFAULT_YOUTUBE_AUTO_COOKIES,
                browser=browser,
                force_refresh=force_refresh,
                log=log,
            )
    except RuntimeError as exc:
        log(f"[提示] 自动读取浏览器 Cookie 失败: {exc}")
    except ValueError as exc:
        log(f"[提示] 自动 Cookie 校验失败: {exc}")
    return None


def _cookie_candidates(platform: Platform) -> list[str]:
    if platform == Platform.TWITTER:
        return ["x_cookies.txt", "x_cookies.json", "x_auto.txt"]
    if platform == Platform.DOUYIN:
        return [
            "douyin_cookies.txt",
            "www.douyin.com_cookies.txt",
            "douyin_auto.txt",
            "douyin_cookies.json",
        ]
    if platform == Platform.XHS:
        return ["xhs_cookies.txt", "xhs_auto.txt", "xhs_cookies.json"]
    if platform == Platform.YOUTUBE:
        return ["youtube_cookies.txt", "youtube_auto.txt", "cookies.txt"]
    return []


def _prepare_cookie_file(cookies_file: Path, log: LogFn) -> Path:
    try:
        resolved = ensure_netscape_cookie_file(cookies_file)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    if resolved != cookies_file:
        log(f"检测到 JSON Cookie，已转换: {resolved.name}")
    return resolved


def _auto_cookie_file(platform: Platform, log: LogFn) -> Path | None:
    for name in _cookie_candidates(platform):
        for path in (COOKIES_DIR / name, COOKIES_DIR / f"{Path(name).stem}_netscape.txt"):
            if not path.is_file():
                continue
            prepared = _prepare_cookie_file(path, log)
            if cookie_matches_platform(prepared, platform.value):
                log(f"自动匹配 {platform_label(platform)} Cookie: {path.name}")
                return prepared
    return None


def _resolve_cookie_file(
    platform: Platform,
    cookies_file: Path | None,
    cookies_from_browser: str | None,
    auto_browser: str | None,
    options: dict,
    log: LogFn,
) -> tuple[bool, Path | None]:
    cookie_platforms = (
        Platform.DOUYIN,
        Platform.TWITTER,
        Platform.XHS,
        Platform.YOUTUBE,
    )

    if cookies_file and cookies_file.is_file():
        prepared = _prepare_cookie_file(cookies_file, log)
        if platform in cookie_platforms:
            if cookie_matches_platform(prepared, platform.value):
                if platform == Platform.DOUYIN:
                    validate_douyin_cookies(prepared)
                log(f"使用指定 Cookie: {prepared.name}")
                _log_cookie_summary(prepared, platform, log)
                options["cookiefile"] = str(prepared)
                return True, prepared
            log(f"跳过 Cookie 文件（与 {platform_label(platform)} 不匹配）: {cookies_file.name}")
        else:
            log(f"跳过 Cookie 文件（{platform_label(platform)} 无需 Cookie）")

    # YouTube: prefer no cookies first; pull browser cookies only on 403 retry.
    if platform == Platform.YOUTUBE:
        if cookies_from_browser:
            browser = cookies_from_browser.strip().lower()
            log(f"从浏览器读取 Cookie (yt-dlp): {browser}")
            options["cookiesfrombrowser"] = (browser,)
            return True, None
        return False, None

    auto_path = _auto_browser_cookie_file(platform, auto_browser, log)
    if auto_path:
        if platform == Platform.DOUYIN:
            validate_douyin_cookies(auto_path)
        log(f"使用浏览器自动 Cookie: {auto_path.name}")
        _log_cookie_summary(auto_path, platform, log)
        options["cookiefile"] = str(auto_path)
        return True, auto_path

    if cookies_from_browser:
        browser = cookies_from_browser.strip().lower()
        log(f"从浏览器读取 Cookie (yt-dlp): {browser}")
        options["cookiesfrombrowser"] = (browser,)
        return True, None

    cached = _auto_cookie_file(platform, log)
    if cached:
        if platform == Platform.DOUYIN:
            validate_douyin_cookies(cached)
        log(f"使用本地 Cookie: {cached.name}")
        _log_cookie_summary(cached, platform, log)
        options["cookiefile"] = str(cached)
        return True, cached

    if platform == Platform.XHS:
        log("[提示] 小红书通常无需 Cookie；若失败请在浏览器登录后再试")
        return False, None

    return False, None


def _cookie_db_error_hint() -> str:
    return (
        "无法读取浏览器 Cookie 数据库。\n\n"
        "请先在 Chrome 打开对应网站（douyin.com / x.com / youtube.com），然后重试。\n"
        "或运行 pip install browser-cookie3 后重新打开程序。"
    )


def _json_cookie_error_hint() -> str:
    return "Cookie 文件格式不对，请用 Get cookies.txt LOCALLY 导出 Netscape 格式。"


def _douyin_cookie_error_hint() -> str:
    return (
        "抖音需要 Cookie。请先在 Chrome 打开 https://www.douyin.com 看几个视频，"
        "然后重新下载。程序会自动从浏览器读取。"
    )


def _twitter_cookie_error_hint() -> str:
    return (
        "推特/X 需要登录 Cookie。Chrome 已加密 Cookie，不能从磁盘读取。\n"
        "请打开 chrome://inspect/#remote-debugging，打开远程调试开关，并在弹窗里点允许。"
    )


# ----------------------- 推特 fxtwitter 直链兜底 -----------------------
# 很多推文对“游客”被标成 TweetTombstone（受限），syndication API 与
# guest-token yt-dlp 都会失败；fxtwitter API 无需登录即可返回 mp4 直链。
FXTWITTER_API = "https://api.fxtwitter.com/status"
_TWITTER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
_ILLEGAL_FN_RE = re.compile(r'[\\/:*?"<>|\r\n\t]')


def _extract_tweet_id(url: str) -> str | None:
    m = re.search(r"/status(?:es)?/(\d+)", url)
    return m.group(1) if m else None


def _sanitize_filename(name: str, fallback: str = "twitter_video", limit: int = 80) -> str:
    cleaned = _ILLEGAL_FN_RE.sub(" ", (name or "")).strip().strip(".")
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        cleaned = fallback
    return cleaned[:limit]


def _download_twitter_via_fxtwitter(
    url: str,
    out_dir: Path,
    proxy: str | None,
    log: LogFn,
) -> dict | None:
    """用 fxtwitter API 直连下载推特视频/图片。成功返回 info dict, 失败返回 None。"""
    import requests

    tweet_id = _extract_tweet_id(url)
    if not tweet_id:
        return None
    proxies = {"http": proxy, "https": proxy} if proxy else None
    headers = {"User-Agent": _TWITTER_UA}

    log("yt-dlp 失败, 改用 fxtwitter 直链解析（可绕过游客受限）…")
    try:
        r = requests.get(
            f"{FXTWITTER_API}/{tweet_id}", headers=headers, proxies=proxies, timeout=30
        )
        if r.status_code != 200:
            log(f"fxtwitter 返回 HTTP {r.status_code}")
            return None
        data = r.json()
    except Exception as exc:
        log(f"fxtwitter 请求失败: {exc}")
        return None

    tweet = (data or {}).get("tweet") or {}
    if not tweet:
        log("fxtwitter 无推文数据")
        return None

    media = tweet.get("media") or {}
    videos = media.get("videos") or []
    photos = media.get("photos") or []
    author = tweet.get("author") or {}
    name = author.get("name") or author.get("screen_name") or "twitter"
    text = (tweet.get("text") or "").strip()
    base = _sanitize_filename(f"{name} - {text or text}")

    out_dir.mkdir(parents=True, exist_ok=True)
    saved_videos: list[str] = []
    multi = len(videos) > 1
    for i, v in enumerate(videos, 1):
        vurl = v.get("url")
        if not vurl:
            continue
        dst = out_dir / (f"{base} ({i}).mp4" if multi else f"{base}.mp4")
        try:
            with requests.get(
                vurl, headers=headers, proxies=proxies, timeout=180, stream=True
            ) as rr:
                rr.raise_for_status()
                with open(dst, "wb") as f:
                    for chunk in rr.iter_content(chunk_size=1024 * 256):
                        if chunk:
                            f.write(chunk)
            saved_videos.append(str(dst))
            log(f"视频 {i}/{len(videos)} 已下载: {dst.name}")
        except Exception as exc:
            log(f"视频 {i} 直链下载失败: {exc}")

    for i, ph in enumerate(photos, 1):
        purl = ph.get("url")
        if not purl:
            continue
        ext = ".jpg"
        em = re.search(r"\.(jpg|jpeg|png|webp)(\?|$)", str(purl).lower())
        if em:
            ext = "." + em.group(1)
        dst = out_dir / f"{base}_img{i:02d}{ext}"
        try:
            rr = requests.get(purl, headers=headers, proxies=proxies, timeout=60)
            rr.raise_for_status()
            dst.write_bytes(rr.content)
            log(f"图片 {i}/{len(photos)} 已下载: {dst.name}")
        except Exception as exc:
            log(f"图片 {i} 下载失败: {exc}")

    if not saved_videos and not photos:
        return None

    duration = (videos[0].get("duration") if videos else None)
    return {
        "id": tweet_id,
        "title": base,
        "description": text,
        "duration": duration,
        "filepath": saved_videos[0] if saved_videos else None,
    }


def _youtube_error_hint(exc: BaseException | None = None) -> str:
    msg = str(exc or "").lower()
    if "unavailable" in msg or "not available" in msg:
        return (
            "该视频仍无法下载。浏览器能播但程序不能，通常是：\n"
            "1. 未读到你正在用的 Chrome 登录 Cookie（请按提示重启 Chrome）\n"
            "2. 程序代理节点和 Chrome 不是同一出口（请在 Clash 切换节点）\n"
            "3. 确认代理已开启（默认 127.0.0.1:7890）"
        )
    if "403" in msg or "forbidden" in msg:
        return (
            "YouTube 返回 403。请确认 Node.js、代理，并允许从 Chrome 读取 Cookie。"
        )
    return "YouTube 下载失败。请确认 Node.js、代理，并允许从 Chrome 读取 Cookie。"


def _apply_youtube_impersonate(options: dict, log: LogFn) -> None:
    try:
        from yt_dlp.networking.impersonate import ImpersonateTarget

        target = ImpersonateTarget.from_str("chrome")
        options["impersonate"] = target
        log("已启用浏览器 TLS 伪装 (chrome)")
    except Exception as exc:
        log(f"[提示] TLS 伪装不可用: {exc}")


def _youtube_client_attempts() -> list[list[str]]:
    # Keep short: unavailable rarely recovers by hopping clients alone.
    return [
        ["default", "-android_sdkless"],
        ["web", "web_safari", "tv", "web_music"],
    ]



def _resolve_proxy(platform: Platform, auto_proxy: bool, proxy: str | None) -> str | None:
    if not auto_proxy:
        return (proxy or "").strip() or None
    if proxy is not None and proxy.strip():
        return proxy.strip()
    return platform_auto_proxy(platform)


def _download_instagram_images(
    url: str,
    proxy: str | None,
    out_dir: Path,
    *,
    log: LogFn,
    ask_login=None,
) -> dict | None:
    log("=" * 42)
    log("识别平台: Instagram  下载帖子全部图片")
    log(f"网络: {'代理 ' + proxy if proxy else '复用浏览器'}")
    log("=" * 42)
    log(f"链接: {url}")
    log(f"保存到: {out_dir}")
    from instagram_images import download_instagram_images

    return download_instagram_images(
        url,
        out_dir,
        proxy=proxy,
        log=log,
        ask_login=ask_login,
    )


def download_with_yt_dlp(
    url: str,
    cookies_file: Path | None = None,
    *,
    cookies_from_browser: str | None = None,
    auto_browser: str | None = "auto",
    auto_proxy: bool = True,
    proxy: str | None = None,
    log: LogFn = print,
    progress: ProgressFn | None = None,
    quiet: bool = False,
    ask_login: Callable[[str, str], bool] | None = None,
) -> dict | None:
    import yt_dlp

    pasted = url.strip()
    url = extract_media_url(pasted)
    platform = detect_platform(url)
    resolved_proxy = _resolve_proxy(platform, auto_proxy, proxy)

    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

    if platform == Platform.INSTAGRAM:
        return _download_instagram_images(
            url,
            resolved_proxy,
            DOWNLOAD_DIR / "pic",
            log=log,
            ask_login=ask_login,
        )

    def progress_hook(data: dict) -> None:
        if progress is not None:
            progress(data)

    log("=" * 42)
    log(f"识别平台: {describe_auto_settings(platform)}")
    if resolved_proxy:
        log(f"网络: 代理 {resolved_proxy}")
    else:
        log("网络: 直连")
    log("=" * 42)

    options: dict = {
        "outtmpl": str(DOWNLOAD_DIR / "%(title)s.%(ext)s"),
        "noplaylist": True,
        "quiet": quiet,
        "no_warnings": quiet,
        "logger": _YtdlpLogger(log),
        "progress_hooks": [progress_hook],
        # YouTube EJS challenges need a JS runtime; default is Deno-only.
        "js_runtimes": _js_runtimes(),
    }

    # Forced Chrome UA breaks some YouTube player-client downloads (HTTP 403).
    if platform == Platform.YOUTUBE:
        options["http_headers"] = {
            "Referer": _referer_for_platform(platform),
        }
        options["extractor_args"] = {
            "youtube": {
                "player_client": _youtube_client_attempts()[0],
            }
        }
        _apply_youtube_impersonate(options, log)
    else:
        options["http_headers"] = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            "Referer": _referer_for_platform(platform),
        }

    if platform == Platform.DOUYIN:
        options["http_headers"]["Origin"] = "https://www.douyin.com"

    has_cookies, cookie_path = _resolve_cookie_file(
        platform,
        cookies_file,
        cookies_from_browser,
        auto_browser,
        options,
        log,
    )

    if platform == Platform.DOUYIN:
        if not has_cookies or not cookie_path:
            raise RuntimeError(_douyin_cookie_error_hint())

        log("开始下载")
        if url != pasted:
            log("已从分享文案中提取链接")
        log(f"链接: {url}")
        log(f"保存到: {DOWNLOAD_DIR}")

        def _run_douyin(cookie: Path) -> dict:
            from douyin_fallback import download_douyin_video

            return download_douyin_video(
                url,
                cookie,
                output_dir=DOWNLOAD_DIR,
                log=log,
                progress=progress,
            )

        try:
            info = _run_douyin(cookie_path)
        except RuntimeError as exc:
            if cookies_file and cookies_file.is_file():
                raise
            msg = str(exc)
            if "网页解析失败" not in msg and "Cookie" not in msg:
                raise
            log("下载失败，正在刷新抖音 Cookie...")
            fresh = _auto_browser_cookie_file(
                platform, auto_browser, log, force_refresh=True
            )
            if not fresh:
                raise
            info = _run_douyin(fresh)

        log("下载完成")
        return info

    if platform == Platform.TWITTER and not has_cookies:
        log("磁盘读不到推特 Cookie（Chrome 已加密），改为从正在使用的 Chrome 读取...")
        try:
            from youtube_session import ensure_x_cookies

            cookie_path = ensure_x_cookies(
                DEFAULT_X_AUTO_COOKIES,
                log=log,
                ask=ask_login,
            )
        except Exception as exc:
            # 不致命：拿不到登录 Cookie 也继续，yt-dlp 先以游客身份试，
            # 失败后会回退到无需登录的 fxtwitter 直链。
            log(f"[提示] 从 Chrome 读取登录 Cookie 失败: {exc}")
            cookie_path = None
        if cookie_path:
            options["cookiefile"] = str(cookie_path)
            has_cookies = True
            _log_cookie_summary(cookie_path, platform, log)

    if resolved_proxy:
        options["proxy"] = resolved_proxy

    log("开始下载")
    if url != pasted:
        log("已从分享文案中提取链接")
    log(f"链接: {url}")
    log(f"保存到: {DOWNLOAD_DIR}")

    def _run_ytdlp() -> dict | None:
        info: dict | None = None
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=False)
            if info:
                title = info.get("title") or "未知标题"
                duration = info.get("duration")
                log("解析成功")
                log(f"  标题: {title}")
                if duration:
                    log(f"  时长: {duration} 秒")
            downloader.download([url])
        return info

    def _is_youtube_403(exc: BaseException) -> bool:
        msg = str(exc).lower()
        return "403" in msg or "forbidden" in msg

    def _is_youtube_unavailable(exc: BaseException) -> bool:
        msg = str(exc).lower()
        return "unavailable" in msg or "not available" in msg

    def _retry_youtube(exc: BaseException) -> dict | None:
        nonlocal has_cookies

        # 1) One short alternate-client attempt
        for clients in _youtube_client_attempts()[1:]:
            log(f"换播放器客户端重试: {','.join(clients)}")
            options.setdefault("extractor_args", {}).setdefault("youtube", {})[
                "player_client"
            ] = clients
            try:
                return _run_ytdlp()
            except Exception as retry_exc:
                exc = retry_exc

        # 2) Pull real Chrome login cookies via CDP (or login fallback)
        try:
            from youtube_session import ensure_youtube_cookies, looks_logged_in

            log("浏览器能播说明需要登录 Cookie，正在从 Chrome 读取...")
            cookie_path = ensure_youtube_cookies(
                DEFAULT_YOUTUBE_AUTO_COOKIES,
                proxy=resolved_proxy,
                video_url=url,
                log=log,
                ask=ask_login,
            )
            options["cookiefile"] = str(cookie_path)
            has_cookies = True

            # Quick sanity on login markers
            text = cookie_path.read_text(encoding="utf-8", errors="ignore")
            names = {
                line.split("\t")[5]
                for line in text.splitlines()
                if line and not line.startswith("#") and line.count("\t") >= 6
            }
            if not looks_logged_in([{"name": n} for n in names]):
                log("[警告] 仍未检测到登录 Cookie，下载可能继续失败")

            options.setdefault("extractor_args", {}).setdefault("youtube", {})[
                "player_client"
            ] = ["default", "web", "web_safari", "tv", "-android_sdkless"]
            return _run_ytdlp()
        except Exception as cookie_exc:
            log(f"[提示] 读取 Chrome Cookie 失败: {cookie_exc}")
            exc = cookie_exc

        raise RuntimeError(f"{exc}\n\n{_youtube_error_hint(exc)}") from exc

    try:
        info = _run_ytdlp()
    except Exception as exc:
        msg = str(exc)
        if "Could not copy Chrome cookie database" in msg or "cookie database" in msg.lower():
            raise RuntimeError(_cookie_db_error_hint()) from exc
        if "Netscape formatted, not JSON" in msg or "not JSON" in msg:
            raise RuntimeError(_json_cookie_error_hint()) from exc
        if platform == Platform.TWITTER:
            # yt-dlp 失败（多为游客受限/TweetTombstone）：先用 fxtwitter 直链兜底，
            # 无需登录即可取到 mp4。
            fx = _download_twitter_via_fxtwitter(url, DOWNLOAD_DIR, resolved_proxy, log)
            if fx:
                log("下载完成")
                return fx
            # fxtwitter 也拿不到：尝试刷新登录 Cookie 后重试 yt-dlp。
            if has_cookies and not cookies_file:
                log("fxtwitter 也未取到, 正在从 Chrome 重新读取推特 Cookie...")
                try:
                    from youtube_session import ensure_x_cookies

                    fresh = ensure_x_cookies(
                        DEFAULT_X_AUTO_COOKIES,
                        log=log,
                        ask=ask_login,
                    )
                except Exception as refresh_exc:
                    log(f"[提示] 刷新推特 Cookie 失败: {refresh_exc}")
                    fresh = None
                if fresh:
                    options["cookiefile"] = str(fresh)
                    info = _run_ytdlp()
                    log("下载完成")
                    return info
            raise RuntimeError(f"{exc}\n\n{_twitter_cookie_error_hint()}") from exc
        if platform == Platform.YOUTUBE and (
            _is_youtube_403(exc) or _is_youtube_unavailable(exc)
        ):
            info = _retry_youtube(exc)
            log("下载完成")
            return info
        if platform == Platform.YOUTUBE:
            raise RuntimeError(f"{exc}\n\n{_youtube_error_hint(exc)}") from exc
        raise

    log("下载完成")
    return info
