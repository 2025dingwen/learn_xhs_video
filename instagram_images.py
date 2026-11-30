#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download every image (and clip) from an Instagram post/reel.

Instagram hides post media behind JS rendering + (often) a login / age gate,
so plain requests and headless browsers get an empty page. The only reliable
way is to render the post in a REAL logged-in Chrome, exactly like the rest of
this app does for YouTube / X:

  1. Reuse a Chrome already exposing remote debugging (connect_over_cdp).
  2. Otherwise open a dedicated persistent profile (chrome_ig_profile) and let
     the user log into Instagram once; the session is remembered afterwards.

Images are collected by walking the carousel (Next arrow / ArrowRight) and
downloading every full-resolution <img> the page renders.
"""

from __future__ import annotations

import base64
import re
import socket
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse
from urllib.request import urlopen

LogFn = Callable[[str], None]
AskFn = Callable[[str, str], bool]

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
# Post/reel media live under /v/t51.<id>-15/ ; avatars & UI icons use -19/-6/-1
# so the -15 token cleanly isolates the actual slides.
_MEDIA_RE = re.compile(r"/v/t51\.\d+-15/", re.I)
_SHORTCODE_RE = re.compile(
    r"instagram\.com/(?:p|reel|tv|stories/[^/]+)/([A-Za-z0-9_-]+)", re.I
)
_EXT_RE = re.compile(r"\.(jpg|jpeg|png|webp|mp4)(?:_|$|\?)", re.I)
_DEBUG_PORT = 9222
_MAX_SLIDES = 30


def _port_open(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def _devtools_endpoint() -> str | None:
    """WS endpoint written by chrome://inspect remote debugging (Chrome 136+)."""
    local = Path(__import__("os").environ.get("LOCALAPPDATA", ""))
    path = local / "Google/Chrome/User Data/DevToolsActivePort"
    if not path.is_file():
        return None
    lines = [
        ln.strip()
        for ln in path.read_text(encoding="utf-8", errors="ignore").splitlines()
        if ln.strip()
    ]
    if len(lines) < 2 or not lines[0].isdigit():
        return None
    ws = lines[1] if lines[1].startswith("/") else f"/{lines[1]}"
    return f"ws://127.0.0.1:{lines[0]}{ws}"


def extract_shortcode(url: str) -> str | None:
    m = _SHORTCODE_RE.search(url or "")
    return m.group(1) if m else None


def canonical_url(url: str) -> str:
    """Strip ?img_index=.. etc. so the full post page renders."""
    m = _SHORTCODE_RE.search(url or "")
    if not m:
        return (url or "").split("?")[0]
    kind = re.search(r"instagram\.com/(p|reel|tv)/", url or "", re.I)
    seg = kind.group(1) if kind else "p"
    return f"https://www.instagram.com/{seg}/{m.group(1)}/"


def _media_key(src: str) -> str:
    return src.split("?", 1)[0]


def _collect_media(page, current_shortcode: str | None = None) -> set[str]:
    """Collect media URLs that belong to THIS post only.

    There is no reliable <article> wrapper in Instagram's current web layout.
    The post's own slides render big (~450px) inside div._aagu, while the
    'More posts' recommendation grid lives in div._ac7v and every thumbnail is
    wrapped in <a href="/p/OTHER/">. So we keep /-15/ (or .mp4) media but drop
    anything inside ._ac7v, and drop anything whose nearest post link points
    to a DIFFERENT shortcode than the one we are downloading.
    """
    js = r"""
    (args) => {
      const shortcode = args.shortcode;
      const seen = new Set();
      const out = [];
      const nodes = document.querySelectorAll('main img, main video');
      for (const i of nodes) {
        const s = i.currentSrc || i.src || i.getAttribute('src') || '';
        if (!s || s.indexOf('data:') === 0) continue;
        if (!(s.indexOf('cdninstagram') > -1 || s.indexOf('fbcdn') > -1 || s.indexOf('instagram.com') > -1)) continue;
        const isMedia = /\/v\/t51\.\d+-15\//.test(s) || /\.mp4(\?|$)/i.test(s);
        if (!isMedia) continue;
        if (i.closest('._ac7v')) continue;
        const a = i.closest('a[href]');
        if (a && shortcode) {
          const m = (a.getAttribute('href') || '').match(/\/(?:p|reel|tv)\/([A-Za-z0-9_-]+)/);
          if (m && m[1] !== shortcode) continue;
        }
        const key = s.split('?')[0];
        if (!seen.has(key)) { seen.add(key); out.push(key + '|' + s); }
      }
      return out;
    }
    """
    try:
        items = page.evaluate(js, {"shortcode": current_shortcode})
    except Exception:
        return set()
    return set(items)


def _advance(page, step: int) -> None:
    for sel in (
        "button[aria-label='Next']",
        "span[aria-label='Next']",
        "button[aria-label='next']",
    ):
        try:
            btn = page.query_selector(sel)
            if btn:
                btn.click()
                return
        except Exception:
            pass
    try:
        page.keyboard.press("ArrowRight")
    except Exception:
        pass


def _looks_gated(page) -> bool:
    try:
        text = page.inner_text("body", timeout=3000)
    except Exception:
        return False
    low = text.lower()
    return (
        "log in" in low
        or "login" in low
        or "登录" in text
        or "sign up" in low
        or "注册" in text
        or "age restriction" in low
        or "年龄限制" in text
    )


def _download_one(context, page, url: str, dest: Path, log: LogFn) -> bool:
    # Preferred: the browser's own request context (uses its cookies + network).
    try:
        resp = context.request.get(url, timeout=120000)
        if resp.ok:
            dest.write_bytes(resp.body())
            return True
        log(f"  request.get HTTP {resp.status}, 改用页内抓取")
    except Exception as exc:
        log(f"  request.get 失败: {exc}，改用页内抓取")
    # Fallback: fetch inside the rendered page and return base64.
    try:
        b64 = page.evaluate(
            """async (u) => {
                const r = await fetch(u);
                if (!r.ok) return null;
                const buf = new Uint8Array(await r.arrayBuffer());
                let bin = ''; const c = 8192;
                for (let i=0;i<buf.length;i+=c) bin += String.fromCharCode.apply(null, buf.subarray(i,i+c));
                return btoa(bin);
            }""",
            url,
        )
        if b64:
            dest.write_bytes(base64.b64decode(b64))
            return True
    except Exception as exc:
        log(f"  页内抓取失败: {exc}")
    return False


def _ext_for(url: str) -> str:
    low = url.lower()
    if ".mp4" in low:
        return ".mp4"
    m = _EXT_RE.search(low)
    if m:
        return "." + m.group(1)
    return ".jpg"


def _run_in_context(context, page, target: str, log, out_dir: Path, base: str, ask_login: AskFn | None = None):
    """Navigate + walk carousel + download. Returns count saved."""
    page.goto(target, wait_until="domcontentloaded", timeout=90000)
    page.wait_for_timeout(4000)

    found: set[str] = _collect_media(page, base)
    # If nothing and page looks login/age gated, ask user to log in then retry.
    if not found and _looks_gated(page):
        msg = (
            "Instagram 需要登录才能显示这个帖子的图片"
            "（部分内容还有年龄限制）。\n"
            "请在当前浏览器窗口里登录 instagram.com，\n"
            "登录并能看到帖子后点「是」继续；点「否」取消。"
        )
        ok = True if ask_login is None else bool(ask_login("需要登录 Instagram", msg))
        if not ok:
            raise RuntimeError("已取消：未登录 Instagram，无法读取帖子图片")
        page.goto(target, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_timeout(4000)
        found = _collect_media(page, base)

    # Walk the carousel to reveal every slide.
    stale = 0
    for _ in range(_MAX_SLIDES):
        before = len(found)
        _advance(page, _)
        page.wait_for_timeout(1300)
        found |= _collect_media(page, base)
        if len(found) == before:
            stale += 1
            if stale >= 3:
                break
        else:
            stale = 0

    ordered = sorted(found, key=lambda k: k.split("|", 1)[0])
    if not ordered:
        raise RuntimeError(
            "没有解析到图片。\n"
            "可能是私密帖子、链接失效，或浏览器里未登录该 IG 账号。"
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    saved = 0
    for idx, entry in enumerate(ordered, 1):
        full = entry.split("|", 1)[1]
        dest = out_dir / f"{base}_{idx:02d}{_ext_for(full)}"
        log(f"下载第 {idx}/{len(ordered)} 张 ")
        if _download_one(context, page, full, dest, log):
            log(f"  已保存: {dest.name}")
            saved += 1
        else:
            log(f"  第 {idx} 张下载失败")
    return saved, len(ordered)


def download_instagram_images(
    url: str,
    out_dir: Path,
    *,
    proxy: str | None = None,
    profile_dir: Path | None = None,
    log: LogFn = print,
    ask_login: AskFn | None = None,
    headless: bool = False,
) -> dict:
    from playwright.sync_api import sync_playwright

    target = canonical_url(url)
    shortcode = extract_shortcode(target) or "instagram"
    base = shortcode

    endpoint = _devtools_endpoint() or (
        f"http://127.0.0.1:{_DEBUG_PORT}" if _port_open(_DEBUG_PORT) else None
    )

    with sync_playwright() as pw:
        if endpoint:
            log("检测到已开启远程调试的 Chrome，复用你已登录的浏览器")
            browser = pw.chromium.connect_over_cdp(endpoint, timeout=120000)
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            page = context.new_page()
            owns = (browser, context, page, False)
        else:
            if profile_dir is None:
                profile_dir = Path(__file__).resolve().parent / "chrome_ig_profile"
            profile_dir.mkdir(parents=True, exist_ok=True)
            log("正在打开专用浏览器窗口（首次需在里登录 Instagram，之后会自动记住）")
            kwargs = {
                "user_data_dir": str(profile_dir),
                "headless": headless,
                "user_agent": _UA,
                "viewport": {"width": 1280, "height": 900},
                "locale": "en-US",
                "args": ["--disable-blink-features=AutomationControlled"],
            }
            if proxy:
                kwargs["proxy"] = {"server": proxy}
            # Prefer the real installed Google Chrome (stealthier + no need to
            # run `playwright install`); fall back to the bundled Chromium.
            try:
                context = pw.chromium.launch_persistent_context(
                    channel="chrome", **kwargs
                )
            except Exception:
                context = pw.chromium.launch_persistent_context(**kwargs)
            page = context.pages[0] if context.pages else context.new_page()
            owns = (None, context, page, True)

        try:
            saved, total = _run_in_context(context, page, target, log, out_dir, base, ask_login)
        finally:
            try:
                if owns[3]:
                    context.close()
                else:
                    page.close()
                    # never close the user's own Chrome; just disconnect
                    owns[0].close()
            except Exception:
                pass

    log(f"完成：帖子共识别 {total} 个媒体，成功保存 {saved} 个  {out_dir}")
    return {
        "id": shortcode,
        "title": f"Instagram {shortcode}",
        "images": total,
        "saved": saved,
        "dir": str(out_dir),
    }
