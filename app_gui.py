#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Video downloader GUI - auto-detect platform, cookies, and proxy."""

from __future__ import annotations

import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from settings import COOKIES_DIR, DEFAULT_PROXY, DEFAULT_URL, DOWNLOAD_DIR
from site_detect import preview_from_text


APP_TITLE = "视频下载 - 学习版"
WINDOW_SIZE = "720x580"


class DownloaderApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry(WINDOW_SIZE)
        self.minsize(640, 480)
        self._downloading = False
        self._advanced_cookie: Path | None = None
        self._advanced_proxy: str | None = None
        self._advanced_browser = "auto"
        self._build_ui()
        self.after(100, self._check_dependencies_async)

    def _check_dependencies_async(self) -> None:
        def work() -> None:
            try:
                from download_core import check_yt_dlp

                ok = check_yt_dlp()
            except Exception:
                ok = False
            self.after(0, lambda: self._on_dependencies_checked(ok))

        threading.Thread(target=work, daemon=True).start()

    def _on_dependencies_checked(self, ok: bool) -> None:
        if ok:
            return
        self._append_log("未检测到 yt-dlp，请先运行 run_gui.bat")
        self.download_btn.config(state="disabled")

    def _build_ui(self) -> None:
        pad = {"padx": 12, "pady": 6}

        header = ttk.Label(
            self,
            text="粘贴链接即可 · 抖音 / 小红书 / B站 / 推特 / YouTube / Instagram(帖子全部图片)",
            font=("Microsoft YaHei UI", 12, "bold"),
        )
        header.pack(anchor="w", **pad)

        url_frame = ttk.LabelFrame(self, text="分享内容 / 链接")
        url_frame.pack(fill="x", **pad)

        url_row = ttk.Frame(url_frame)
        url_row.pack(fill="x", padx=8, pady=8)

        self.url_box = scrolledtext.ScrolledText(
            url_row, height=4, wrap="word", font=("Consolas", 10)
        )
        self.url_box.pack(side="left", fill="both", expand=True)
        self.url_box.insert("1.0", DEFAULT_URL)
        self.url_box.bind("<KeyRelease>", self._on_url_changed)

        ttk.Button(
            url_row,
            text="粘贴",
            width=8,
            command=self._paste_from_clipboard,
        ).pack(side="right", padx=(8, 0), anchor="n")

        self.platform_var = tk.StringVar(value=preview_from_text(DEFAULT_URL))
        ttk.Label(
            self,
            textvariable=self.platform_var,
            foreground="#0066aa",
            wraplength=680,
        ).pack(anchor="w", padx=12, pady=(0, 4))

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill="x", **pad)

        self.download_btn = ttk.Button(
            btn_frame, text="开始下载", command=self._start_download
        )
        self.download_btn.pack(side="left")

        ttk.Button(btn_frame, text="打开下载文件夹", command=self._open_folder).pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(btn_frame, text="清空日志", command=self._clear_log).pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(btn_frame, text="高级选项...", command=self._show_advanced).pack(
            side="left", padx=(8, 0)
        )
        self.update_btn = ttk.Button(btn_frame, text="更新", command=self._run_update)
        self.update_btn.pack(side="left", padx=(8, 0))

        self.progress = ttk.Progressbar(self, mode="indeterminate")
        self.progress.pack(fill="x", **pad)

        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(self, textvariable=self.status_var).pack(anchor="w", padx=12)

        log_frame = ttk.LabelFrame(self, text="运行日志")
        log_frame.pack(fill="both", expand=True, **pad)

        self.log_box = scrolledtext.ScrolledText(
            log_frame, height=14, wrap="word", font=("Consolas", 10)
        )
        self.log_box.pack(fill="both", expand=True, padx=8, pady=8)

        tip = (
            "无需切换设置：抖音/小红书/B站自动直连 + 自动 Cookie；"
            "推特/YouTube/Instagram 自动走代理。Instagram 粘贴帖子链接即可下载全部图片，"
            "需浏览器已登录 Instagram(程序会复用你的 Chrome 或开一个登录窗口)。"
        )
        ttk.Label(self, text=tip, foreground="#666666", wraplength=680).pack(
            anchor="w", padx=12, pady=(0, 8)
        )

    def _on_url_changed(self, _event=None) -> None:
        text = self.url_box.get("1.0", tk.END)
        self.platform_var.set(preview_from_text(text))

    def _show_advanced(self) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("高级选项")
        dialog.geometry("520x280")
        dialog.transient(self)
        dialog.grab_set()

        cookie_var = tk.StringVar(
            value=str(self._advanced_cookie) if self._advanced_cookie else ""
        )
        proxy_mode = tk.StringVar(value="auto")
        if self._advanced_proxy == "":
            proxy_mode.set("direct")
        elif self._advanced_proxy:
            proxy_mode.set("custom")

        custom_proxy_var = tk.StringVar(value=self._advanced_proxy or DEFAULT_PROXY)
        browser_var = tk.StringVar(value=self._advanced_browser)

        if self._advanced_proxy is None and self._advanced_cookie is None:
            proxy_mode.set("auto")
            browser_var.set("auto")

        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="手动 Cookie 文件（留空=全自动）:").pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(4, 10))
        ttk.Entry(row, textvariable=cookie_var, width=48).pack(side="left", fill="x", expand=True)
        ttk.Button(
            row,
            text="浏览",
            command=lambda: cookie_var.set(
                filedialog.askopenfilename(
                    initialdir=str(COOKIES_DIR) if COOKIES_DIR.exists() else None,
                    filetypes=[("Cookie files", "*.txt"), ("All files", "*.*")],
                )
                or cookie_var.get()
            ),
        ).pack(side="left", padx=(6, 0))

        ttk.Label(frame, text="网络模式:").pack(anchor="w")
        ttk.Radiobutton(frame, text="自动（推荐）", variable=proxy_mode, value="auto").pack(
            anchor="w"
        )
        ttk.Radiobutton(frame, text="强制直连", variable=proxy_mode, value="direct").pack(
            anchor="w"
        )
        ttk.Radiobutton(frame, text="自定义代理", variable=proxy_mode, value="custom").pack(
            anchor="w"
        )
        ttk.Entry(frame, textvariable=custom_proxy_var, width=50).pack(anchor="w", pady=(0, 8))

        ttk.Label(frame, text="浏览器 Cookie 来源:").pack(anchor="w")
        ttk.Combobox(
            frame,
            textvariable=browser_var,
            values=["auto", "chrome", "edge", "firefox", "none"],
            state="readonly",
            width=16,
        ).pack(anchor="w", pady=(4, 10))

        def save() -> None:
            text = cookie_var.get().strip()
            self._advanced_cookie = Path(text) if text else None
            mode = proxy_mode.get()
            if mode == "auto":
                self._advanced_proxy = None
            elif mode == "direct":
                self._advanced_proxy = ""
            else:
                self._advanced_proxy = custom_proxy_var.get().strip() or DEFAULT_PROXY
            self._advanced_browser = browser_var.get()
            dialog.destroy()
            self.status_var.set("高级选项已保存")

        ttk.Button(frame, text="确定", command=save).pack(anchor="e")

    def _run_update(self) -> None:
        bat_path = Path(__file__).parent / "update_ytdlp.bat"
        if not bat_path.is_file():
            messagebox.showerror("错误", f"找不到更新脚本:\n{bat_path}")
            return
        self.update_btn.config(state="disabled")
        self.status_var.set("正在更新 yt-dlp...")
        self._append_log("===== 开始更新 yt-dlp =====")

        def worker() -> None:
            import subprocess

            try:
                proc = subprocess.Popen(
                    ["cmd", "/c", str(bat_path)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                for line in proc.stdout:
                    self._ui(self._append_log, line.rstrip())
                proc.wait()
                if proc.returncode == 0:
                    self._ui(self._append_log, "===== 更新完成 =====")
                    self._ui(self.status_var.set, "更新完成")
                else:
                    self._ui(self._append_log, f"===== 更新失败 (exit {proc.returncode}) =====")
                    self._ui(self.status_var.set, "更新失败")
            except Exception as exc:
                self._ui(self._append_log, f"更新出错: {exc}")
                self._ui(self.status_var.set, "更新出错")
            finally:
                self._ui(self.update_btn.config, {"state": "normal"})

        threading.Thread(target=worker, daemon=True).start()

    def _paste_from_clipboard(self) -> None:
        try:
            text = self.clipboard_get()
        except tk.TclError:
            messagebox.showwarning("提示", "剪贴板为空，或当前不是文本内容")
            return
        text = text.strip()
        if not text:
            messagebox.showwarning("提示", "剪贴板里没有可用文字")
            return
        self.url_box.delete("1.0", tk.END)
        self.url_box.insert("1.0", text)
        self._on_url_changed()
        self.status_var.set("已从剪贴板粘贴")

    def _open_folder(self) -> None:
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(DOWNLOAD_DIR)

    def _clear_log(self) -> None:
        self.log_box.delete("1.0", tk.END)

    def _append_log(self, message: str) -> None:
        self.log_box.insert(tk.END, message + "\n")
        self.log_box.see(tk.END)

    def _ui(self, fn, *args) -> None:
        self.after(0, fn, *args)

    def _set_busy(self, busy: bool) -> None:
        self._downloading = busy
        state = "disabled" if busy else "normal"
        self.download_btn.config(state=state)
        if busy:
            self.progress.start(12)
            self.status_var.set("正在下载...")
        else:
            self.progress.stop()
            self.status_var.set("就绪")

    def _on_progress(self, data: dict) -> None:
        status = data.get("status")
        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            done = data.get("downloaded_bytes") or 0
            if total:
                pct = done * 100 / total
                self._ui(self.status_var.set, f"下载中 {pct:.1f}%")
            else:
                self._ui(self.status_var.set, "下载中...")
        elif status == "finished":
            filename = data.get("filename") or ""
            self._ui(self._append_log, f"文件已写入: {filename}")

    def _start_download(self) -> None:
        if self._downloading:
            return

        url = self.url_box.get("1.0", tk.END).strip()
        if not url:
            messagebox.showwarning("提示", "请先粘贴视频链接")
            return

        cookies = self._advanced_cookie
        if cookies and not cookies.is_file():
            messagebox.showerror("错误", f"高级选项中的 Cookie 文件不存在:\n{cookies}")
            return

        auto_browser = self._advanced_browser
        if auto_browser == "none":
            auto_browser = None

        auto_proxy = self._advanced_proxy is None
        manual_proxy = None if auto_proxy else self._advanced_proxy

        self._set_busy(True)

        def worker() -> None:
            def log(msg: str) -> None:
                self._ui(self._append_log, str(msg))

            def ask_login(title: str, message: str) -> bool:
                result: dict[str, bool] = {"ok": False}
                done = threading.Event()

                def show() -> None:
                    result["ok"] = bool(messagebox.askyesno(title, message))
                    done.set()

                self.after(0, show)
                done.wait(timeout=600)
                return bool(result["ok"])

            try:
                from download_core import download_with_yt_dlp

                download_with_yt_dlp(
                    url,
                    cookies,
                    auto_browser=auto_browser,
                    auto_proxy=auto_proxy,
                    proxy=manual_proxy,
                    log=log,
                    progress=self._on_progress,
                    quiet=True,
                    ask_login=ask_login,
                )
                self._ui(messagebox.showinfo, "完成", "下载完成，请打开 downloads 文件夹查看")
            except Exception as exc:
                self._ui(self._append_log, f"下载失败: {exc}")
                self._ui(
                    messagebox.showerror,
                    "下载失败",
                    f"{exc}\n\n提示:\n"
                    "程序会自动识别平台和 Cookie。\n"
                    "抖音: 先在 Chrome 打开 douyin.com\n"
                    "B站: 先在 Chrome 打开 bilibili.com\n"
                    "推特: 打开 chrome://inspect/#remote-debugging 并打开远程调试\n"
                    "油管: 浏览器能播时，按提示重启 Chrome 以读取登录 Cookie",
                )
            finally:
                self._ui(self._set_busy, False)

        threading.Thread(target=worker, daemon=True).start()


def main() -> None:
    app = DownloaderApp()
    app.mainloop()


if __name__ == "__main__":
    main()
