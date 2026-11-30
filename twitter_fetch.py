#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""推特帖子抓取脚本: 提取正文 + 下载视频/图片, 输出 JSON。

由 learn_xhs_video 的 venv python 执行, 供 t2v_gui 子进程调用。
用法: python twitter_fetch.py <url> --out-dir <dir>
stdout 逐行输出进度(以 [fetch] 开头), 末行输出结果 JSON。

抓取策略:
  1) 主方案: 推特官方 syndication API (cdn.syndication.twimg.com)
     - 无需 cookie, 文字/图片/视频帖均可
     - 正文 = text; 图片 = photos[]; 视频 = video.variants[](mp4 直链)
  2) 回退: yt-dlp (复用 download_core/site_detect), 用于 syndication 失败
     或视频直链下载失败时。
"""
import sys
import re
import json
import argparse
from pathlib import Path

# 确保能 import 同目录的 download_core / site_detect / settings
sys.path.insert(0, str(Path(__file__).resolve().parent))

VIDEO_EXTS = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v")
IMAGE_EXTS = ("jpg", "jpeg", "png", "webp")
SYNDICATION_URL = "https://cdn.syndication.twimg.com/tweet-result"
FXTWITTER_API = "https://api.fxtwitter.com/status"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def log(msg):
    print(f"[fetch] {msg}", flush=True)


def emit(result):
    """输出最终 JSON 到 stdout 末行。"""
    print(json.dumps(result, ensure_ascii=False), flush=True)


def _extract_tweet_id(url):
    """从推特 URL 提取推文数字 ID。"""
    m = re.search(r"/status(?:es)?/(\d+)", url)
    return m.group(1) if m else None


def _syndication_token(tweet_id):
    """推特网页端 embed 用的 token 算法。"""
    return ((int(tweet_id) / 1e15) * 3.141592653589793).__format__(".6e").replace("e+", "e")


def _normalize_tweet_image(url):
    """把推特图片 URL 规范化为原图。"""
    if "pbs.twimg.com" not in url:
        return url
    if re.search(r"name=\w+", url):
        url = re.sub(r"name=\w+", "name=orig", url)
    elif "?" in url:
        url = url + "&name=orig"
    else:
        url = url + "?name=orig"
    return url


def _download_images(urls, out_dir, proxy, headers):
    """用 requests 下载图片到 out_dir, 返回本地路径列表。"""
    import requests
    proxies = {"http": proxy, "https": proxy} if proxy else None
    saved = []
    out_dir.mkdir(parents=True, exist_ok=True)
    for i, u in enumerate(urls, 1):
        try:
            ext = ".jpg"
            em = re.search(r"\.(jpg|jpeg|png|webp)(\?|$)", u.lower())
            if em:
                ext = "." + em.group(1)
            dst = out_dir / f"img_{i:02d}{ext}"
            r = requests.get(u, headers=headers, proxies=proxies, timeout=30)
            r.raise_for_status()
            dst.write_bytes(r.content)
            saved.append(str(dst))
            log(f"图片 {i}/{len(urls)} 已下载: {dst.name}")
        except Exception as e:
            log(f"图片 {i} 下载失败: {e}")
    return saved


def _download_video(url, out_dir, proxy, headers):
    """直接下载视频直链到 out_dir, 返回本地路径(失败返回空串)。"""
    import requests
    proxies = {"http": proxy, "https": proxy} if proxy else None
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        dst = out_dir / "video.mp4"
        with requests.get(url, headers=headers, proxies=proxies,
                          timeout=120, stream=True) as r:
            r.raise_for_status()
            with open(dst, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)
        log(f"视频已下载: {dst.name}")
        return str(dst)
    except Exception as e:
        log(f"视频直链下载失败: {e}")
        return ""


def _fetch_fxtwitter_tweet(tweet_id, proxy):
    """通过 fxtwitter API 获取完整推文 dict（无需登录, 能绕过游客受限）。失败返回 None。"""
    import requests
    proxies = {"http": proxy, "https": proxy} if proxy else None
    try:
        r = requests.get(f"{FXTWITTER_API}/{tweet_id}",
                         headers={"User-Agent": UA}, proxies=proxies, timeout=20)
        if r.status_code != 200:
            return None
        return (r.json() or {}).get("tweet") or None
    except Exception as e:
        log(f"fxtwitter 请求失败: {e}")
        return None


def _fetch_full_text_fxtwitter(tweet_id, proxy):
    """通过 fxtwitter API 获取完整推文正文（长推文不截断）。失败返回空串。"""
    tweet = _fetch_fxtwitter_tweet(tweet_id, proxy)
    return ((tweet or {}).get("text") or "").strip()


def _fetch_via_syndication(tweet_id, out_dir, proxy):
    """主方案: syndication API。成功返回 result dict, 失败返回 None。"""
    import requests
    proxies = {"http": proxy, "https": proxy} if proxy else None
    headers = {"User-Agent": UA}
    token = _syndication_token(tweet_id)
    log("使用 syndication API 解析帖子…")
    try:
        r = requests.get(SYNDICATION_URL,
                         params={"id": tweet_id, "token": token, "lang": "en"},
                         headers=headers, proxies=proxies, timeout=30)
    except Exception as e:
        log(f"syndication 请求失败: {e}")
        return None
    if r.status_code != 200:
        log(f"syndication 返回 HTTP {r.status_code}")
        return None
    try:
        d = r.json()
    except Exception as e:
        log(f"syndication 响应非 JSON: {e}")
        return None
    if not isinstance(d, dict) or d.get("__typename") not in ("Tweet",):
        log(f"syndication 无有效推文数据: {d.get('__typename')}")
        return None

    text = (d.get("text") or "").strip()

    # 长推文补全: syndication 对 Twitter Blue 长帖会截断正文,
    # 用 fxtwitter API 获取完整文本, 取较长的那个
    full_text = _fetch_full_text_fxtwitter(tweet_id, proxy)
    if len(full_text) > len(text):
        log(f"检测到长推文, 已补全正文: {len(text)} → {len(full_text)} 字")
        text = full_text

    user = d.get("user") or {}
    title = user.get("name") or user.get("screen_name") or ""

    # 图片
    image_urls = []
    for p in (d.get("photos") or []):
        u = p.get("url")
        if u:
            image_urls.append(_normalize_tweet_image(u))
    # 若 photos 缺失, 从 mediaDetails 兜底
    if not image_urls:
        for m in (d.get("mediaDetails") or []):
            if m.get("type") == "photo" and m.get("media_url_https"):
                image_urls.append(_normalize_tweet_image(m["media_url_https"]))

    log(f"正文长度: {len(text)} 字 | 图片: {len(image_urls)} 张")
    images = _download_images(image_urls, out_dir, proxy, headers) if image_urls else []

    # 视频: 选码率最高的 mp4 直链
    video_path = ""
    video_obj = d.get("video") or {}
    variants = video_obj.get("variants") or []
    mp4s = [v for v in variants
            if (v.get("type") == "video/mp4" or str(v.get("src", "")).endswith(".mp4"))
            and v.get("src")]
    if mp4s:
        mp4s.sort(key=lambda v: v.get("bitrate") or 0, reverse=True)
        log("检测到视频, 开始下载…")
        video_path = _download_video(mp4s[0]["src"], out_dir, proxy, headers)

    if not text and not video_path and not images:
        return None

    return {
        "ok": True,
        "text": text,
        "title": title,
        "duration": video_obj.get("duration"),
        "video": video_path,
        "images": images,
    }


def _fetch_via_fxtwitter(tweet_id, out_dir, proxy):
    """回退方案 1: fxtwitter API。无需登录, 能取到 syndication 被标墓碑的受限推文。
    成功返回 result dict, 失败返回 None。"""
    tweet = _fetch_fxtwitter_tweet(tweet_id, proxy)
    if not tweet:
        return None
    text = (tweet.get("text") or "").strip()
    author = tweet.get("author") or {}
    title = author.get("name") or author.get("screen_name") or ""
    media = tweet.get("media") or {}

    headers = {"User-Agent": UA}
    # 图片
    image_urls = [_normalize_tweet_image(p["url"])
                  for p in (media.get("photos") or []) if p.get("url")]
    images = _download_images(image_urls, out_dir, proxy, headers) if image_urls else []

    # 视频: 取最高码率 mp4 直链
    video_path = ""
    duration = None
    videos = media.get("videos") or []
    if videos:
        def _bitrate(v):
            if v.get("bitrate"):
                return v["bitrate"]
            return (v.get("width") or 0) * (v.get("height") or 0)
        videos.sort(key=_bitrate, reverse=True)
        vurl = videos[0].get("url")
        duration = videos[0].get("duration")
        if vurl:
            log("[fxtwitter] 检测到视频, 开始下载…")
            video_path = _download_video(vurl, out_dir, proxy, headers)

    if not text and not video_path and not images:
        return None
    log(f"[fxtwitter] 正文长度: {len(text)} 字 | 图片: {len(images)} 张 | 视频: {bool(video_path)}")
    return {
        "ok": True,
        "text": text,
        "title": title,
        "duration": duration,
        "video": video_path,
        "images": images,
    }


# ----------------------- yt-dlp 回退 -----------------------

def _is_image_url(u):
    low = u.lower()
    if "video_thumb" in low or "emoji" in low or "profile_images" in low:
        return False
    if "pbs.twimg.com/media" in low:
        return True
    return bool(re.search(r"\.(jpg|jpeg|png|webp)(\?|$)", low))


def _collect_images_ytdlp(info):
    urls = []
    seen = set()

    def _add(u):
        if not u or not _is_image_url(u):
            return
        u = _normalize_tweet_image(u)
        key = re.sub(r"[?&]name=\w+", "", u)
        if key not in seen:
            seen.add(key)
            urls.append(u)

    def _from_thumbs(thumbs):
        for t in thumbs or []:
            if isinstance(t, dict):
                _add(t.get("url"))

    _from_thumbs(info.get("thumbnails"))
    if info.get("ext") in IMAGE_EXTS and info.get("url"):
        _add(info["url"])
    if info.get("_type") == "playlist":
        for ent in info.get("entries") or []:
            if isinstance(ent, dict):
                _from_thumbs(ent.get("thumbnails"))
                if ent.get("ext") in IMAGE_EXTS and ent.get("url"):
                    _add(ent["url"])
    return urls


def _collect_text_ytdlp(info):
    text = (info.get("description") or "").strip()
    if not text:
        text = (info.get("title") or "").strip()
    if not text and info.get("_type") == "playlist":
        for ent in info.get("entries") or []:
            if isinstance(ent, dict):
                t = (ent.get("description") or ent.get("title") or "").strip()
                if t:
                    text = t
                    break
    return text


def _fetch_via_ytdlp(url, out_dir):
    """回退方案: yt-dlp。成功返回 result dict, 失败返回带 error 的 dict。"""
    try:
        import yt_dlp
        from site_detect import detect_platform, Platform, platform_auto_proxy
        from download_core import _referer_for_platform, _resolve_cookie_file
    except Exception as e:
        return {"ok": False, "error": f"导入依赖失败: {e}"}

    platform = detect_platform(url)
    proxy = platform_auto_proxy(platform)
    log(f"[yt-dlp] 平台: {platform.value} | 代理: {proxy or '直连'}")

    headers = {"User-Agent": UA, "Referer": _referer_for_platform(platform)}
    base_options = {
        "outtmpl": str(out_dir / "%(id)s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "http_headers": headers,
    }
    try:
        _resolve_cookie_file(platform, None, None, "auto", base_options, log)
    except Exception as e:
        log(f"cookie 处理提示: {e}")
    if proxy:
        base_options["proxy"] = proxy

    log("[yt-dlp] 正在解析帖子…")
    try:
        with yt_dlp.YoutubeDL(dict(base_options, noplaylist=False)) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        return {"ok": False, "error": f"解析失败: {e}"}
    if not info:
        return {"ok": False, "error": "未获取到帖子信息"}

    text = _collect_text_ytdlp(info)
    title = (info.get("title") or "").strip()
    duration = info.get("duration")

    video_path = ""
    has_video = bool(info.get("formats")) and bool(info.get("duration"))
    if has_video:
        log("[yt-dlp] 检测到视频, 开始下载…")
        try:
            dl_opts = dict(
                base_options,
                noplaylist=True,
                format="bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                merge_output_format="mp4",
            )
            with yt_dlp.YoutubeDL(dl_opts) as ydl:
                ydl.download([url])
            vids = sorted(
                [p for p in out_dir.glob("*") if p.suffix.lower() in VIDEO_EXTS],
                key=lambda p: p.stat().st_mtime, reverse=True)
            if vids:
                video_path = str(vids[0])
                log(f"[yt-dlp] 视频已下载: {vids[0].name}")
        except Exception as e:
            log(f"[yt-dlp] 视频下载失败: {e}")

    image_urls = _collect_images_ytdlp(info)
    images = _download_images(image_urls, out_dir, proxy, headers) if image_urls else []

    if not text and not video_path and not images:
        return {"ok": False, "error": "帖子无正文/视频/图片, 无法提取"}

    return {
        "ok": True,
        "text": text,
        "title": title,
        "duration": duration,
        "video": video_path,
        "images": images,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    url = args.url.strip()
    # 强制 stdout/stderr 用 UTF-8 (被 pythonw 无控制台父进程调用时, 默认 GBK 会乱码)
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 默认代理(推特需代理)
    proxy = "http://127.0.0.1:7890"
    try:
        from settings import DEFAULT_PROXY
        proxy = DEFAULT_PROXY
    except Exception:
        pass

    tweet_id = _extract_tweet_id(url)
    if tweet_id:
        result = _fetch_via_syndication(tweet_id, out_dir, proxy)
        if result:
            emit(result)
            return
        log("syndication 未取到数据(可能为游客受限/墓碑), 回退到 fxtwitter…")
        result = _fetch_via_fxtwitter(tweet_id, out_dir, proxy)
        if result:
            emit(result)
            return
        log("fxtwitter 也未取到, 回退到 yt-dlp…")

    result = _fetch_via_ytdlp(url, out_dir)
    if result.get("ok"):
        emit(result)
        return

    # 失败: 推特给明确提示
    err = result.get("error", "未知错误")
    if "twitter.com" in url or "x.com" in url:
        hint = ("推特抓取失败。请确认: 1) 代理 http://127.0.0.1:7890 已开启; "
                "2) 链接为有效推文。原始错误: " + err)
        emit({"ok": False, "error": hint})
    else:
        emit({"ok": False, "error": err})


if __name__ == "__main__":
    main()
