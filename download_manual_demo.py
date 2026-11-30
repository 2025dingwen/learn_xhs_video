#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
手动请求演示 - 理解「爬虫」在做什么

这个文件不保证能下载成功（小红书有反爬），
但可以帮助你理解编程里的几个核心概念：

  1. import     - 引入别人写好的库（requests）
  2. 变量       - 把 URL、headers 存起来
  3. 函数       - 把「发请求」「保存文件」封装成可复用的块
  4. HTTP       - 浏览器和服务器之间的「对话」
  5. 正则/JSON  - 从网页文本里找出视频地址

运行：python download_manual_demo.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import requests

# ---------- 第 1 步：准备「请求头」 ----------
# 服务器会看 User-Agent，判断你是不是正常浏览器
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.xiaohongshu.com/",
}

NOTE_URL = (
    "https://www.xiaohongshu.com/discovery/item/6a09bb4c000000003601848b"
)


def fetch_page_html(url: str) -> str:
    """
    用 GET 请求获取网页 HTML 文本。

    requests.get(url) 相当于浏览器地址栏回车。
    response.text 是服务器返回的正文（字符串）。
    """
    print(f"[1] 正在请求页面: {url}")
    response = requests.get(url, headers=HEADERS, timeout=15)
    # raise_for_status：如果返回 403/404 等错误状态码，会抛异常
    response.raise_for_status()
    print(f"    状态码: {response.status_code}（200 表示成功）")
    print(f"    正文长度: {len(response.text)} 字符")
    return response.text


def try_find_video_url_in_html(html: str) -> list[str]:
    """
    尝试从 HTML 里找出看起来像视频地址的链接。

    正则表达式 re.findall 会在一大段文本里匹配符合模式的子串。
    小红书真实结构经常变，这里只是教学演示。
    """
    print("[2] 在 HTML 里搜索可能的视频 URL ...")

    # 匹配 http(s) 开头、以 .mp4 结尾的链接（简化版）
    mp4_links = re.findall(r"https?://[^\s\"'<>]+\.mp4[^\s\"'<>]*", html)
    print(f"    找到 {len(mp4_links)} 个疑似 .mp4 链接")

    # 有些站点把数据放在 <script> 里的 JSON（如 window.__INITIAL_STATE__）
    state_match = re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;?\s*</script>", html, re.S)
    if state_match:
        print("    发现 window.__INITIAL_STATE__ 数据块（页面内嵌 JSON）")
        try:
            # 只取前 500 字符预览，完整 JSON 可能很大
            preview = state_match.group(1)[:500]
            print(f"    JSON 预览: {preview}...")
        except json.JSONDecodeError:
            print("    JSON 解析失败（页面结构可能已变化）")

    return mp4_links


def download_file(url: str, save_path: Path, chunk_size: int = 1024 * 1024) -> None:
    """
    流式下载文件到本地。

    stream=True：不一次性把整个文件读进内存，而是一块一块（chunk）写盘。
    chunk_size=1MB：每次读 1 兆字节。
    """
    print(f"[3] 正在下载: {url}")
    with requests.get(url, headers=HEADERS, stream=True, timeout=60) as response:
        response.raise_for_status()
        total = int(response.headers.get("content-length", 0))
        downloaded = 0

        with save_path.open("wb") as file:
            for chunk in response.iter_content(chunk_size=chunk_size):
                if not chunk:
                    continue
                file.write(chunk)
                downloaded += len(chunk)
                if total:
                    percent = downloaded * 100 // total
                    print(f"\r    进度: {percent}%", end="", flush=True)
        print(f"\n    已保存: {save_path}")


def main() -> None:
    output_dir = Path(__file__).resolve().parent / "downloads"
    output_dir.mkdir(exist_ok=True)

    try:
        html = fetch_page_html(NOTE_URL)
    except requests.RequestException as exc:
        print(f"请求失败: {exc}")
        print("这很正常：小红书常要求登录 Cookie，请优先用 download_video.py + yt-dlp")
        return

    links = try_find_video_url_in_html(html)
    if not links:
        print("\n未能从 HTML 直接找到视频链接。")
        print("结论：现代网站多用 API + 登录校验，手动解析很难，所以实际项目常用 yt-dlp。")
        return

    # 只演示下载第一个找到的链接
    save_path = output_dir / "manual_demo.mp4"
    try:
        download_file(links[0], save_path)
    except requests.RequestException as exc:
        print(f"下载失败: {exc}")


if __name__ == "__main__":
    main()
