# 小红书主流媒体视频下载器 - 可以下载抖音小红书油管推特B站等多数平台里的视频

用一个小项目理解：**URL → 发请求 → 解析 → 保存文件**。

## 项目里有什么

| 文件 | 作用 |
|------|------|
| `download_video.py` | **命令行版**，带参数 |
| `app_gui.py` | **图形界面版**（tkinter） |
| `download_core.py` | 下载核心逻辑（CLI 和 GUI 共用） |
| `run.bat` | 命令行一键运行 |
| `run_gui.bat` | **双击打开可视化界面** |
| `download_manual_demo.py` | **进阶理解**，手写 requests，看爬虫原理 |
| `run.bat` | 双击运行（自动建虚拟环境、装依赖、下载） |
| `downloads/` | 下载好的视频会出现在这里 |

## 快速开始

### 图形界面（推荐）

1. 双击 **`run_gui.bat`**
2. 粘贴小红书分享链接
3. 点击 **「开始下载」**
4. 完成后点 **「打开下载文件夹」**

### 命令行

```bat
cd /d F:\learn_xhs_video
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python download_video.py
```

换自己的链接：

```bat
python download_video.py "https://www.xiaohongshu.com/discovery/item/你的笔记ID?..."
```

## 编程概念对照（学这个比只会下载更重要）

```text
变量     url = "https://..."     把数据存进「盒子」
函数     def download(...):      把重复逻辑打包成一块
库       import requests         用别人写好的工具
HTTP     GET / POST              浏览器和网站「说话」的方式
条件     if cookies_file:        根据不同情况走不同分支
循环     for chunk in ...:       大文件一块块处理
异常     try / except            出错时不至于整个程序崩溃
```

建议阅读顺序：

1. `download_video.py` 从头到尾读一遍注释
2. 运行 `download_manual_demo.py` 看「纯 requests」为什么难
3. 试着改 `DEFAULT_URL`、改 `DOWNLOAD_DIR` 路径，观察变化

## 下载失败怎么办

1. **链接过期**：小红书分享链接里的 `xsec_token` 会失效，重新点「分享 → 复制链接」
2. **需要登录**：浏览器安装 [Get cookies.txt LOCALLY](https://chromewebstore.google.com/) 扩展，登录小红书后导出 `cookies.txt` 到本目录，然后：

   ```bat
   python download_video.py "你的链接" --cookies cookies.txt
   ```

3. **更新 yt-dlp**：

   ```bat
   pip install -U yt-dlp
   ```

## 法律与礼貌

- 仅用于**个人学习**，理解 HTTP 和文件下载
- 不要批量爬取、不要商用、不要绕过平台限制做大规模采集
- 视频版权归原作者所有

## 下一步可以学什么

- [Python 官方教程（中文）](https://docs.python.org/zh-cn/3/tutorial/)
- `requests` 文档：练手抓公开 API（如天气、汇率）
- `yt-dlp` 源码：看「一个网站一个 extractor」是怎么组织的
