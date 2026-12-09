# VideoDownload — 基于 yt-dlp 的 Windows 视频下载器

<img width="900" height="710" alt="vd" src="https://github.com/user-attachments/assets/62d7adeb-5c87-4d41-b297-9190f4db77aa" />

tkinter 写的桌面下载器，底层用 **yt-dlp** 库解析、**ffmpeg** 合并音视频与转换音频。
主流程：粘贴链接 → 解析 → 选清晰度/格式 → 选目录 → 下载。**全程无弹窗**，提示只在状态行和日志区。

> [!IMPORTANT]
> **使用须知**
>
> 本项目仅供个人学习、研究与**自有内容的备份**使用。
>
> - 请遵守目标网站的服务条款与当地法律。未获得授权时，下载受版权保护的内容可能侵权。
> - `yt-dlp` 等第三方组件的行为由其各自项目负责，本项目仅提供图形界面。
> - 请勿将本工具用于商业用途、批量抓取或再分发他人作品。
>
> 使用本软件即表示你已知悉并自行承担相应责任。

## 功能

| 能力 | 说明 |
| --- | --- |
| 解析 | 标题、时长、UP 主、缩略图；按分辨率聚合清晰度（144p ~ 8K），显示估算体积 |
| 格式 | 视频：自动 / mp4 / mkv / webm；音频：mp3 / m4a / wav / flac |
| 下载 | 多线程分片、断点续传、进度 + 速度 + 剩余时间 |
| 合并 | DASH 流自动 `bestvideo+bestaudio`，由 ffmpeg `-c copy` 无损合并 |
| 容错 | 容器不兼容自动回退 MKV；常见错误转成中文提示 |
| 浏览器扩展 | 页面悬浮按钮 / 工具栏弹窗一键发送链接，可同步登录 cookies |

## 快速开始

**用发布包**：解压后双击 `VideoDownload.exe`，无需安装 Python。`ffmpeg.exe` / `ffprobe.exe`
必须与 exe 同目录（发布包已附带）。

**源码运行**（Python 3.11+）：

```bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

## 使用

1. 粘贴链接 → 点 **解析**（或回车）
2. 选 **清晰度**（选音频格式时自动禁用）→ 选 **输出格式**
3. 选 **保存目录** → 点 **开始下载**
4. 完成后点 **打开文件夹**，会在资源管理器里选中该文件

数据位置：设置 `%LOCALAPPDATA%\VideoDownload\settings.json`，cookies 同目录 `cookies.txt`，
启动失败日志同目录 `startup-error.log`。

## ffmpeg

查找顺序：`YTDIP_FFMPEG` 环境变量 → exe 同目录 → exe 同目录 `bin\` → 系统 `PATH`。
`ffprobe` 从 ffmpeg 同目录自动找，找不到只少校验、不影响下载。

发布包附带**自编译精简 ffmpeg 9.0.2**（约 5MB，LGPL-2.1-or-later，保留 x86 SIMD 汇编，
实测性能与官方完整构建一致），构建脚本见 [`tools/build_ffmpeg.sh`](tools/build_ffmpeg.sh)。

需要更全的编码支持时可换成上游完整构建，解压后把 `ffmpeg.exe`（连同 `ffprobe.exe`）放到 exe 同目录：

- <https://www.gyan.dev/ffmpeg/builds/> → `ffmpeg-release-essentials.zip`
- <https://github.com/BtbN/FFmpeg-Builds/releases> → `ffmpeg-master-latest-win64-gpl.zip`

## 浏览器扩展

Manifest V3，Chrome / Edge：打开 `chrome://extensions` → 开启**开发者模式** →
**加载已解压的扩展程序** → 选 `extension/` 目录。

- 支持站点：YouTube（含 Shorts / Music）、Vimeo、Instagram、Facebook、X / Twitter、Bilibili、StashMedia、TikTok
- 页面右下角悬浮按钮可拖拽，位置按站点记忆；也可用工具栏弹窗发送
- **同步 cookies**：需要登录的视频，在弹窗点「同步 cookies 到程序」；也可用界面里
  「cookies 文件」或环境变量 `YTDIP_COOKIES` 指定自己导出的 `cookies.txt`

> cookies 等同账号凭据，请勿分享。程序只接受视频站点及其登录依赖域，只监听 `127.0.0.1`。
>
> **JS 运行时**：YouTube 部分视频需要 Node.js / deno 才能拿到完整格式，程序启动时自动探测
> （也可用 `YTDIP_JS_RUNTIME` 指定）。缺失时少数视频只能拿到 storyboard 缩略图格式。

## 打包

```bat
build.bat
```

等效手动命令：

```bat
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean VideoDownload.spec
copy ffmpeg.exe dist\
copy ffprobe.exe dist\
```

产物：`dist\VideoDownload.exe`（单文件，无控制台窗口）。PyInstaller 单文件模式的资源解压在
`%TEMP%` 且进程退出即删除，所以设置、cookies、日志都放在 `%LOCALAPPDATA%`，下载目录用户自选。

## 测试

```bat
rem 默认：B 站测试视频，360p/mp4 + mp3
.venv\Scripts\python.exe tests\test_download.py

rem 指定链接、清晰度与格式
.venv\Scripts\python.exe tests\test_download.py --url "<链接>" --height 2160 --fmt mp4
```

会真实联网，覆盖无效链接、解析、视频下载（含合并）、音频转换，产物在 `tests\_out\`，末尾打印 PASS/FAIL。

## 已知限制

- 需要登录的内容要先同步一次 cookies，否则无法解析
- 机器上没有 Node / deno 时，部分 YouTube 视频拿不到完整格式
- `remote_components` 首次使用需联网下载组件，离线环境会失败
- 只处理播放列表的第一条；一次只跑一个下载任务
- cookies 明文保存在本机，等同于账号凭据

## 目录结构

```
main.py                 启动入口
app/                    核心逻辑（core 解析/下载、ui 界面、bridge 扩展桥接、cookies、config、util）
extension/              浏览器扩展（background / content / popup / icons）
tools/                  图标生成、精简 ffmpeg 构建脚本
tests/                  真实链路测试
VideoDownload.spec      PyInstaller 配置
build.bat               一键打包
```

`core.py` 不依赖 tkinter，耗时操作跑后台线程并用队列回主线程刷新界面。

## 许可证

本项目以 [MIT License](LICENSE) 发布。

第三方依赖各自遵循其许可证：`yt-dlp`（Unlicense）、`Pillow`（HPND）、
`ffmpeg`（随发布包分发，本项目自编译的精简构建，LGPL-2.1-or-later）。