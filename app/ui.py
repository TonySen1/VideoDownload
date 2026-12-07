"""tkinter 界面层。只负责显示与交互，所有耗时工作交给 app.core。"""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any

from . import APP_NAME, REPO_URL, __version__, config, cookies as cookie_util
from .bridge import BridgeServer
from .core import (
    AUDIO_FORMATS,
    BEST_QUALITY,
    VIDEO_CONTAINERS,
    Analyzer,
    DownloadResult,
    DownloadTask,
    ProgressEvent,
    VideoInfo,
    check_environment,
    open_folder,
    open_in_explorer,
)
from .util import (
    ensure_writable_dir,
    human_duration,
    human_eta,
    human_size,
    human_speed,
    load_settings,
    save_settings,
)
from .widgets import (
    FONT_BRAND,
    FONT_MD_BOLD,
    FONT_MONO,
    FONT_SM,
    FONT_SM_BOLD,
    FONT_TITLE,
    FONT_XS,
    THEMES,
    Card,
    InputBox,
    ModernProgressBar,
    RoundedButton,
    StatusPill,
    apply_window_titlebar_theme,
    draw_rounded_rect,
    make_rounded_thumbnail,
)


class VideoDownloadApp:
    """主窗口。"""

    POLL_MS = 80
    THUMB_SIZE = (192, 108)

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()

        self.settings = load_settings()
        saved_theme = self.settings.get("theme", "light")
        self.theme_name = saved_theme if saved_theme in THEMES else "light"
        self.theme = THEMES[self.theme_name]

        self.info: VideoInfo | None = None
        self.analyzer: Analyzer | None = None
        self.task: DownloadTask | None = None
        self.busy = False           # 解析或下载进行中
        self.last_file: Path | None = None
        self._thumb_image: Any = None
        self._thumb_raw: bytes | None = None
        self._logo_image: Any = None
        self._quality_options: list[Any] = []
        self.bridge: BridgeServer | None = None
        self._pending_bridge_url: str | None = None
        self._bridge_lock = threading.Lock()
        self._log_expanded = True
        self._log_count = 0
        self._status_tone = "muted"
        self._yt_dlp_ver = ""

        # 主题化控件登记表，切换浅色/深色时统一刷新
        self._cards: list[Card] = []
        self._buttons: list[RoundedButton] = []
        self._inputs: list[InputBox] = []
        self._pills: list[StatusPill] = []
        self._combo_boxes: list[tk.Frame] = []

        self._style = ttk.Style()
        try:
            self._style.theme_use("clam")
        except tk.TclError:
            pass

        self._build_ui()
        self._apply_theme()
        self._load_env_async()
        self._start_bridge()
        self._poll()

    # ------------------------------------------------------------ 构建界面
    def _build_ui(self) -> None:
        self.root.title(f"{APP_NAME} v{__version__}")
        self._apply_window_icon()
        self.root.geometry("900x710")
        self.root.minsize(800, 640)
        self.root.configure(bg=self.theme["bg"])

        t = self.theme
        self.outer = tk.Frame(self.root, bg=t["bg"])
        self.outer.pack(fill="both", expand=True, padx=18, pady=(14, 14))
        self.outer.columnconfigure(0, weight=1)

        # ============================================================
        # 1. 顶部品牌与状态栏
        # ============================================================
        self.header = tk.Frame(self.outer, bg=t["bg"])
        self.header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.header.columnconfigure(1, weight=1)

        brand_wrap = tk.Frame(self.header, bg=t["bg"])
        brand_wrap.grid(row=0, column=0, sticky="w")
        self._brand_wrap = brand_wrap

        self.logo_canvas = tk.Canvas(
            brand_wrap, width=30, height=30, bg=t["bg"], highlightthickness=0, bd=0
        )
        self.logo_canvas.pack(side="left", padx=(0, 10))
        self._draw_brand_logo()

        self.brand_label = tk.Label(
            brand_wrap, text=APP_NAME, font=FONT_BRAND, bg=t["bg"], fg=t["ink"]
        )
        self.brand_label.pack(side="left")

        self.version_pill = StatusPill(
            brand_wrap,
            f"v{__version__}",
            t,
            tone="neutral",
            parent_bg_key="bg",
            command=self._on_version_click,
        )
        self.version_pill.pack(side="left", padx=(8, 0))
        self._pills.append(self.version_pill)

        # 右侧状态胶囊 + 主题切换
        right_bar = tk.Frame(self.header, bg=t["bg"])
        right_bar.grid(row=0, column=2, sticky="e")
        self._right_bar = right_bar

        self.ffmpeg_pill = StatusPill(right_bar, "检测环境…", t, tone="neutral", parent_bg_key="bg")
        self.ffmpeg_pill.pack(side="left", padx=(0, 6))
        self._pills.append(self.ffmpeg_pill)

        self.bridge_pill = StatusPill(right_bar, "扩展桥接", t, tone="neutral", parent_bg_key="bg")
        self.bridge_pill.pack(side="left", padx=(0, 6))
        self._pills.append(self.bridge_pill)

        self.cookie_pill = StatusPill(right_bar, "Cookies", t, tone="neutral", parent_bg_key="bg")
        self._pills.append(self.cookie_pill)
        # 仅在加载了 cookies 时显示

        self.theme_btn = RoundedButton(
            right_bar,
            "☾ 深色" if self.theme_name == "light" else "☀ 浅色",
            t,
            command=self.on_toggle_theme,
            variant="ghost",
            height=28,
            min_width=68,
            padx=10,
            radius=7,
            font=FONT_XS,
            parent_bg_key="bg",
        )
        self.theme_btn.pack(side="left", padx=(4, 0))
        self._buttons.append(self.theme_btn)

        # ============================================================
        # 2. 卡片 1：链接输入 + 视频预览（合并为一体化 Hero 卡片）
        # ============================================================
        hero_card = Card(self.outer, t, padx=16, pady=14)
        hero_card.grid(row=1, column=0, sticky="ew")
        self._cards.append(hero_card)
        hb = hero_card.body
        hb.columnconfigure(0, weight=1)

        # 输入行
        url_row = tk.Frame(hb, bg=t["card"])
        url_row.grid(row=0, column=0, sticky="ew")
        url_row.columnconfigure(0, weight=1)
        self._url_row = url_row

        self.url_var = tk.StringVar(value=self.settings.get("last_url", ""))
        self.url_input = InputBox(
            url_row,
            t,
            self.url_var,
            placeholder="粘贴视频链接（支持 YouTube、Bilibili、TikTok、Vimeo 等）…",
            height=36,
        )
        self.url_input.grid(row=0, column=0, sticky="ew")
        self.url_input.entry.bind("<Return>", lambda _e: self.on_parse())
        self._inputs.append(self.url_input)

        self.paste_btn = RoundedButton(
            url_row, "粘贴", t, command=self.on_paste,
            variant="secondary", height=36, min_width=66, padx=14,
        )
        self.paste_btn.grid(row=0, column=1, padx=(8, 0))
        self._buttons.append(self.paste_btn)

        self.parse_btn = RoundedButton(
            url_row, "解析视频", t, command=self.on_parse,
            variant="primary", height=36, min_width=92, padx=18,
        )
        self.parse_btn.grid(row=0, column=2, padx=(8, 0))
        self._buttons.append(self.parse_btn)

        # 细分隔线
        self.hero_divider = tk.Frame(hb, bg=t["divider"], height=1)
        self.hero_divider.grid(row=1, column=0, sticky="ew", pady=(13, 13))

        # 视频信息预览区
        preview = tk.Frame(hb, bg=t["card"])
        preview.grid(row=2, column=0, sticky="ew")
        preview.columnconfigure(1, weight=1)
        self._preview_frame = preview

        self.thumb_canvas = tk.Canvas(
            preview,
            width=self.THUMB_SIZE[0],
            height=self.THUMB_SIZE[1],
            bg=t["card"],
            highlightthickness=0,
            bd=0,
        )
        self.thumb_canvas.grid(row=0, column=0, rowspan=3, sticky="nw", padx=(0, 16))
        self._draw_thumb_placeholder()

        info_col = tk.Frame(preview, bg=t["card"])
        info_col.grid(row=0, column=1, rowspan=3, sticky="nsew")
        info_col.columnconfigure(0, weight=1)
        self._info_col = info_col

        self.title_label = tk.Label(
            info_col,
            text="粘贴视频链接开始解析",
            font=FONT_TITLE,
            bg=t["card"],
            fg=t["ink"],
            anchor="w",
            justify="left",
            wraplength=600,
        )
        self.title_label.grid(row=0, column=0, sticky="ew", pady=(2, 0))

        self.meta_label = tk.Label(
            info_col,
            text="支持 4K / 8K 高清视频、纯音频提取，以及浏览器扩展一键发送",
            font=FONT_SM,
            bg=t["card"],
            fg=t["ink_2"],
            anchor="w",
            justify="left",
        )
        self.meta_label.grid(row=1, column=0, sticky="ew", pady=(8, 0))

        self.uploader_label = tk.Label(
            info_col,
            text="",
            font=FONT_SM,
            bg=t["card"],
            fg=t["ink_3"],
            anchor="w",
            justify="left",
        )
        self.uploader_label.grid(row=2, column=0, sticky="ew", pady=(4, 0))

        # ============================================================
        # 3. 卡片 2：下载配置
        # ============================================================
        opt_card = Card(self.outer, t, padx=16, pady=14)
        opt_card.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        self._cards.append(opt_card)
        ob = opt_card.body
        ob.columnconfigure(1, weight=1)
        ob.columnconfigure(3, weight=1)

        # 第一行：清晰度 + 输出格式
        self._opt_labels: list[tk.Label] = []
        lbl_q = tk.Label(ob, text="清晰度", font=FONT_SM_BOLD, bg=t["card"], fg=t["ink_2"], width=7, anchor="w")
        lbl_q.grid(row=0, column=0, sticky="w", padx=(0, 8))
        self._opt_labels.append(lbl_q)

        q_box = self._make_combo_wrapper(ob)
        q_box.grid(row=0, column=1, sticky="ew", padx=(0, 20))
        self.quality_combo = ttk.Combobox(q_box, state="readonly", font=FONT_SM, style="Modern.TCombobox")
        self.quality_combo.pack(fill="both", expand=True, padx=2, pady=2)

        lbl_f = tk.Label(ob, text="输出格式", font=FONT_SM_BOLD, bg=t["card"], fg=t["ink_2"], width=7, anchor="w")
        lbl_f.grid(row=0, column=2, sticky="w", padx=(0, 8))
        self._opt_labels.append(lbl_f)

        f_box = self._make_combo_wrapper(ob)
        f_box.grid(row=0, column=3, sticky="ew")
        self.format_combo = ttk.Combobox(
            f_box,
            state="readonly",
            font=FONT_SM,
            style="Modern.TCombobox",
            values=[*VIDEO_CONTAINERS, *AUDIO_FORMATS],
        )
        saved_fmt = self.settings.get("out_format", "自动")
        self.format_combo.set(saved_fmt if saved_fmt in (*VIDEO_CONTAINERS, *AUDIO_FORMATS) else "自动")
        self.format_combo.pack(fill="both", expand=True, padx=2, pady=2)
        self.format_combo.bind("<<ComboboxSelected>>", lambda _e: self._sync_quality_state())

        # 第二行：保存目录
        lbl_d = tk.Label(ob, text="保存目录", font=FONT_SM_BOLD, bg=t["card"], fg=t["ink_2"], width=7, anchor="w")
        lbl_d.grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(10, 0))
        self._opt_labels.append(lbl_d)

        dir_row = tk.Frame(ob, bg=t["card"])
        dir_row.grid(row=1, column=1, columnspan=3, sticky="ew", pady=(10, 0))
        dir_row.columnconfigure(0, weight=1)
        self._dir_row = dir_row

        default_dir = self.settings.get("save_dir") or str(config.default_download_dir())
        self.dir_var = tk.StringVar(value=default_dir)
        self.dir_input = InputBox(dir_row, t, self.dir_var, placeholder="选择视频保存路径…", height=32)
        self.dir_input.grid(row=0, column=0, sticky="ew")
        self._inputs.append(self.dir_input)

        self.browse_btn = RoundedButton(
            dir_row, "浏览…", t, command=self.on_browse,
            variant="secondary", height=32, min_width=68, padx=12,
        )
        self.browse_btn.grid(row=0, column=1, padx=(8, 0))
        self._buttons.append(self.browse_btn)

        # 第三行：Cookies 文件
        lbl_c = tk.Label(ob, text="Cookies", font=FONT_SM_BOLD, bg=t["card"], fg=t["ink_2"], width=7, anchor="w")
        lbl_c.grid(row=2, column=0, sticky="w", padx=(0, 8), pady=(10, 0))
        self._opt_labels.append(lbl_c)

        ck_row = tk.Frame(ob, bg=t["card"])
        ck_row.grid(row=2, column=1, columnspan=3, sticky="ew", pady=(10, 0))
        ck_row.columnconfigure(0, weight=1)
        self._ck_row = ck_row

        self.cookies_var = tk.StringVar(value=self.settings.get("cookiefile", ""))
        self.cookies_input = InputBox(
            ck_row,
            t,
            self.cookies_var,
            placeholder="可选：遇到需登录 / 年龄限制视频时选择 cookies.txt，或通过浏览器扩展一键同步",
            height=32,
        )
        self.cookies_input.grid(row=0, column=0, sticky="ew")
        self._inputs.append(self.cookies_input)

        self.cookies_btn = RoundedButton(
            ck_row, "选择…", t, command=self.on_pick_cookies,
            variant="secondary", height=32, min_width=68, padx=12,
        )
        self.cookies_btn.grid(row=0, column=1, padx=(8, 0))
        self._buttons.append(self.cookies_btn)

        self.cookies_clear_btn = RoundedButton(
            ck_row, "清除", t, command=self.on_clear_cookies,
            variant="ghost", height=32, min_width=52, padx=8,
        )
        self.cookies_clear_btn.grid(row=0, column=2, padx=(4, 0))
        self._buttons.append(self.cookies_clear_btn)

        # ============================================================
        # 4. 卡片 3：下载操作与实时进度
        # ============================================================
        act_card = Card(self.outer, t, padx=16, pady=14)
        act_card.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self._cards.append(act_card)
        ab = act_card.body
        ab.columnconfigure(0, weight=1)

        btn_row = tk.Frame(ab, bg=t["card"])
        btn_row.grid(row=0, column=0, sticky="ew")
        btn_row.columnconfigure(2, weight=1)
        self._btn_row = btn_row

        self.download_btn = RoundedButton(
            btn_row, "开始下载", t, command=self.on_download,
            variant="primary", height=36, min_width=126, padx=22,
            font=FONT_MD_BOLD, state="disabled",
        )
        self.download_btn.grid(row=0, column=0)
        self._buttons.append(self.download_btn)

        self.cancel_btn = RoundedButton(
            btn_row, "取消下载", t, command=self.on_cancel,
            variant="danger", height=36, min_width=88, padx=14,
            state="disabled",
        )
        self.cancel_btn.grid(row=0, column=1, padx=(8, 0))
        self._buttons.append(self.cancel_btn)

        self.open_btn = RoundedButton(
            btn_row, "打开所在文件夹", t, command=self.on_open_folder,
            variant="secondary", height=36, min_width=116, padx=14,
            state="disabled",
        )
        self.open_btn.grid(row=0, column=3, sticky="e")
        self._buttons.append(self.open_btn)

        self.progress = ModernProgressBar(ab, t, height=8, parent_bg_key="card")
        self.progress.grid(row=1, column=0, sticky="ew", pady=(14, 0))

        stat_row = tk.Frame(ab, bg=t["card"])
        stat_row.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        stat_row.columnconfigure(0, weight=1)
        self._stat_row = stat_row

        self.status_label = tk.Label(
            stat_row, text="就绪", font=FONT_SM, bg=t["card"], fg=t["ink_2"], anchor="w"
        )
        self.status_label.grid(row=0, column=0, sticky="w")

        self.metric_label = tk.Label(
            stat_row, text="", font=FONT_XS, bg=t["card"], fg=t["ink_3"], anchor="e"
        )
        self.metric_label.grid(row=0, column=1, sticky="e")

        # ============================================================
        # 5. 卡片 4：运行日志（可收起 / 清空）
        # ============================================================
        log_card = Card(self.outer, t, padx=14, pady=10)
        log_card.grid(row=4, column=0, sticky="nsew", pady=(10, 0))
        self.outer.rowconfigure(4, weight=1)
        self._cards.append(log_card)
        self._log_card = log_card
        lb = log_card.body
        lb.columnconfigure(0, weight=1)
        lb.rowconfigure(1, weight=1)

        log_head = tk.Frame(lb, bg=t["card"])
        log_head.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        log_head.columnconfigure(1, weight=1)
        self._log_head = log_head

        self.log_title = tk.Label(
            log_head, text="运行日志", font=FONT_SM_BOLD, bg=t["card"], fg=t["ink_2"]
        )
        self.log_title.grid(row=0, column=0, sticky="w")

        self.log_count_label = tk.Label(
            log_head, text="", font=FONT_XS, bg=t["card"], fg=t["ink_3"]
        )
        self.log_count_label.grid(row=0, column=1, sticky="w", padx=(8, 0))

        self.clear_log_btn = RoundedButton(
            log_head, "清空", t, command=self.on_clear_log,
            variant="ghost", height=24, min_width=46, padx=8, radius=6, font=FONT_XS,
        )
        self.clear_log_btn.grid(row=0, column=2, padx=(0, 4))
        self._buttons.append(self.clear_log_btn)

        self.toggle_log_btn = RoundedButton(
            log_head, "收起", t, command=self.on_toggle_log,
            variant="ghost", height=24, min_width=46, padx=8, radius=6, font=FONT_XS,
        )
        self.toggle_log_btn.grid(row=0, column=3)
        self._buttons.append(self.toggle_log_btn)

        self.log_box = tk.Frame(
            lb,
            bg=t["log_bg"],
            highlightthickness=1,
            highlightbackground=t["log_border"],
            bd=0,
        )
        self.log_box.grid(row=1, column=0, sticky="nsew")
        self.log_box.columnconfigure(0, weight=1)
        self.log_box.rowconfigure(0, weight=1)

        self.log_text = tk.Text(
            self.log_box,
            height=7,
            wrap="word",
            font=(FONT_MONO, 9),
            bg=t["log_bg"],
            fg=t["log_fg"],
            insertbackground=t["log_fg"],
            selectbackground=t["accent"],
            selectforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=10,
            pady=8,
            state="disabled",
            spacing1=1,
            spacing3=2,
        )
        self.log_text.grid(row=0, column=0, sticky="nsew")

        self.log_scroll = ttk.Scrollbar(
            self.log_box, orient="vertical", command=self.log_text.yview, style="Modern.Vertical.TScrollbar"
        )
        self.log_scroll.grid(row=0, column=1, sticky="ns", padx=(0, 2), pady=2)
        self.log_text.configure(yscrollcommand=self.log_scroll.set)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Configure>", self._on_window_resize)
        self._sync_quality_state()
        self._log(f"{APP_NAME} v{__version__} 已启动")

    def _make_combo_wrapper(self, parent: tk.Misc) -> tk.Frame:
        t = self.theme
        box = tk.Frame(
            parent,
            bg=t["input_bg"],
            highlightthickness=1,
            highlightbackground=t["input_border"],
            bd=0,
            height=32,
        )
        box.pack_propagate(False)
        self._combo_boxes.append(box)
        return box

    def _on_window_resize(self, event: Any) -> None:
        if event.widget is self.root:
            wrap = max(360, event.width - 310)
            try:
                self.title_label.configure(wraplength=wrap)
            except tk.TclError:
                pass

    def _draw_brand_logo(self) -> None:
        """顶部 30×30 品牌图标：优先用项目图标，失败则绘制品牌绿圆角下载徽标。"""
        c = self.logo_canvas
        c.delete("all")
        c.configure(bg=self.theme["bg"])
        if self._logo_image is None:
            for base in (config.bundle_dir(), config.app_dir()):
                for rel in ("assets/videodownload.ico", "extension/icons/icon128.png"):
                    p = base / rel
                    if p.is_file():
                        try:
                            from PIL import Image, ImageTk

                            img = Image.open(p).convert("RGBA").resize((28, 28), Image.Resampling.LANCZOS)
                            self._logo_image = ImageTk.PhotoImage(img)
                            break
                        except Exception:  # noqa: BLE001
                            continue
                if self._logo_image is not None:
                    break
        if self._logo_image is not None:
            c.create_image(15, 15, image=self._logo_image, anchor="center")
        else:
            draw_rounded_rect(c, 1, 1, 29, 29, 8, fill=self.theme["accent"], outline="")
            c.create_line(15, 8, 15, 19, fill="#ffffff", width=2.2, capstyle="round")
            c.create_line(10, 14, 15, 19, 20, 14, fill="#ffffff", width=2.2, capstyle="round", joinstyle="round")
            c.create_line(9, 22, 21, 22, fill="#ffffff", width=2.2, capstyle="round")

    def _draw_thumb_placeholder(self) -> None:
        """空状态 16:9 圆角占位缩略图。"""
        c = self.thumb_canvas
        t = self.theme
        w, h = self.THUMB_SIZE
        c.delete("all")
        c.configure(bg=t["card"])
        draw_rounded_rect(c, 1, 1, w - 1, h - 1, 10, fill=t["thumb_bg"], outline=t["divider"], width=1)
        cx, cy = w / 2, h / 2 - 8
        r = 16
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=t["card"], outline=t["card_border"], width=1)
        c.create_polygon(
            cx - 4, cy - 6,
            cx - 4, cy + 6,
            cx + 7, cy,
            fill=t["thumb_icon"],
            outline="",
        )
        c.create_text(w / 2, h - 22, text="等待解析视频", fill=t["ink_3"], font=FONT_XS)

    def _apply_window_icon(self) -> None:
        """标题栏 / 任务栏图标。找不到 ico 就静默跳过（不影响功能）。"""
        for base in (config.bundle_dir(), config.app_dir()):
            icon = base / "assets" / "videodownload.ico"
            if icon.is_file():
                try:
                    self.root.iconbitmap(default=str(icon))
                    return
                except tk.TclError:
                    continue
        try:
            icon = config.bundle_dir() / "assets" / "videodownload.ico"
            if icon.is_file():
                self._icon_photo = tk.PhotoImage(file=str(icon))
                self.root.iconphoto(True, self._icon_photo)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ 主题切换
    def on_toggle_theme(self) -> None:
        self.theme_name = "dark" if self.theme_name == "light" else "light"
        self.theme = THEMES[self.theme_name]
        self.settings["theme"] = self.theme_name
        save_settings(self.settings)
        self.theme_btn.set_text("☾ 深色" if self.theme_name == "light" else "☀ 浅色")
        self._apply_theme()

    def _apply_theme(self) -> None:
        t = self.theme
        self.root.configure(bg=t["bg"])
        apply_window_titlebar_theme(self.root, self.theme_name == "dark", t["bg"])

        # ttk 样式（Combobox + Scrollbar）
        self._style.configure(
            "Modern.TCombobox",
            fieldbackground=t["input_bg"],
            background=t["input_bg"],
            foreground=t["ink"],
            arrowcolor=t["ink_2"],
            bordercolor=t["input_bg"],
            lightcolor=t["input_bg"],
            darkcolor=t["input_bg"],
            selectbackground=t["input_bg"],
            selectforeground=t["ink"],
            borderwidth=0,
            relief="flat",
            padding=(8, 4),
        )
        self._style.map(
            "Modern.TCombobox",
            fieldbackground=[
                ("disabled", t["input_disabled_bg"]),
                ("readonly", t["input_bg"]),
            ],
            foreground=[
                ("disabled", t["ink_3"]),
                ("readonly", t["ink"]),
            ],
            background=[
                ("disabled", t["input_disabled_bg"]),
                ("active", t["subtle_hover"]),
                ("readonly", t["input_bg"]),
            ],
            bordercolor=[
                ("disabled", t["input_disabled_bg"]),
                ("focus", t["input_bg"]),
                ("readonly", t["input_bg"]),
            ],
            lightcolor=[
                ("disabled", t["input_disabled_bg"]),
                ("readonly", t["input_bg"]),
            ],
            darkcolor=[
                ("disabled", t["input_disabled_bg"]),
                ("readonly", t["input_bg"]),
            ],
            arrowcolor=[("disabled", t["ink_3"]), ("active", t["ink"])],
        )
        self.root.option_add("*TCombobox*Listbox.background", t["card"])
        self.root.option_add("*TCombobox*Listbox.foreground", t["ink"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", t["accent"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        self.root.option_add("*TCombobox*Listbox.font", FONT_SM)

        self._style.configure(
            "Modern.Vertical.TScrollbar",
            troughcolor=t["log_bg"],
            background=t["scroll_thumb"],
            bordercolor=t["log_bg"],
            arrowcolor=t["log_bg"],
            darkcolor=t["scroll_thumb"],
            lightcolor=t["scroll_thumb"],
            gripcount=0,
            arrowsize=0,
            width=8,
            relief="flat",
        )
        self._style.map(
            "Modern.Vertical.TScrollbar",
            background=[("active", t["scroll_thumb_hover"])],
        )

        # 容器背景
        for f in (self.outer, self.header, self._brand_wrap, self._right_bar):
            f.configure(bg=t["bg"])
        self.brand_label.configure(bg=t["bg"], fg=t["ink"])
        self._draw_brand_logo()

        for card in self._cards:
            card.apply_theme(t)
        for btn in self._buttons:
            btn.apply_theme(t)
        for inp in self._inputs:
            inp.apply_theme(t)
        for pill in self._pills:
            pill.apply_theme(t)
        for box in self._combo_boxes:
            box.configure(bg=t["input_bg"], highlightbackground=t["input_border"])

        for f in (self._url_row, self._preview_frame, self._info_col,
                  self._dir_row, self._ck_row, self._btn_row, self._stat_row, self._log_head):
            f.configure(bg=t["card"])
        self.hero_divider.configure(bg=t["divider"])

        self.title_label.configure(bg=t["card"], fg=t["ink"])
        self.meta_label.configure(bg=t["card"], fg=t["ink_2"])
        self.uploader_label.configure(bg=t["card"], fg=t["ink_3"])
        for lbl in self._opt_labels:
            lbl.configure(bg=t["card"], fg=t["ink_2"])

        self.progress.apply_theme(t)
        self.status_label.configure(bg=t["card"], fg=self._tone_fg(self._status_tone))
        self.metric_label.configure(bg=t["card"], fg=t["ink_3"])

        self.log_title.configure(bg=t["card"], fg=t["ink_2"])
        self.log_count_label.configure(bg=t["card"], fg=t["ink_3"])
        self.log_box.configure(bg=t["log_bg"], highlightbackground=t["log_border"])
        self.log_text.configure(
            bg=t["log_bg"],
            fg=t["log_fg"],
            insertbackground=t["log_fg"],
            selectbackground=t["accent"],
        )
        self.log_text.tag_configure("time", foreground=t["log_time"])
        self.log_text.tag_configure("ok", foreground=t["ok_text"])
        self.log_text.tag_configure("warn", foreground=t["warn_text"])
        self.log_text.tag_configure("err", foreground=t["danger_text"])
        self.log_text.tag_configure("normal", foreground=t["log_fg"])

        # 缩略图背景同步
        self.thumb_canvas.configure(bg=t["card"])
        if self._thumb_image is None:
            self._draw_thumb_placeholder()

    def _tone_fg(self, tone: str) -> str:
        t = self.theme
        return {
            "accent": t["accent_text"],
            "ok": t["ok_text"],
            "warn": t["warn_text"],
            "err": t["danger_text"],
        }.get(tone, t["ink_2"])

    # ------------------------------------------------------------ 版本号链接
    def _on_version_click(self, _event: Any = None) -> None:
        """点击版本号打开项目仓库。"""
        try:
            webbrowser.open(REPO_URL)
            self._log(f"已在浏览器打开项目主页：{REPO_URL}")
        except Exception as exc:  # noqa: BLE001
            self._notify(f"无法打开浏览器：{exc}", "err", "✗")

    # ------------------------------------------------------------ 环境自检
    def _load_env_async(self) -> None:
        def work() -> None:
            try:
                env = check_environment()
            except Exception as exc:  # noqa: BLE001
                env = {"ffmpeg_ok": False, "ffmpeg": None, "error": str(exc)}
            self.events.put(("env", env))

        threading.Thread(target=work, daemon=True).start()

    def _apply_env(self, env: dict) -> None:
        if self.bridge:
            self.bridge_pill.set_status(f"桥接 :{self.bridge.port}", "ok")
        else:
            self.bridge_pill.set_status("桥接未开", "warn")

        self._yt_dlp_ver = str(env.get("yt_dlp_version") or "")
        if self._yt_dlp_ver and not self.busy:
            self.metric_label.configure(text=f"yt-dlp {self._yt_dlp_ver}")

        configured = self.settings.get("cookiefile", "")
        if configured and Path(configured).is_file():
            self.cookies_input.set_value(configured)
        if env.get("cookies_ok") or (configured and Path(configured).is_file()):
            self._show_cookie_pill(True)

        if env.get("ffmpeg_ok"):
            self.ffmpeg_pill.set_status("ffmpeg 就绪", "ok")
            self._log(f"✓ ffmpeg 就绪：{env.get('ffmpeg')}（yt-dlp {self._yt_dlp_ver}）")
        else:
            self.ffmpeg_pill.set_status("缺少 ffmpeg", "warn")
            self._log("⚠ 未检测到 ffmpeg，音视频合并与音频转换将不可用。请把 ffmpeg.exe 放到程序同目录。")

    def _show_cookie_pill(self, active: bool) -> None:
        if active:
            self.cookie_pill.set_status("Cookies 已就绪", "ok")
            if not self.cookie_pill.winfo_ismapped():
                self.cookie_pill.pack(side="left", padx=(0, 6), before=self.theme_btn)
        else:
            if self.cookie_pill.winfo_ismapped():
                self.cookie_pill.pack_forget()

    # ------------------------------------------------------------ 浏览器扩展桥接
    def _start_bridge(self) -> None:
        """启动本机桥接服务，供浏览器扩展把链接投递进来。"""
        bridge = BridgeServer(
            on_submit=self._on_bridge_submit,
            settings=lambda: {"show_pill": True},
            app_version=__version__,
            on_cookies=self._on_bridge_cookies,
        )
        if bridge.start():
            self.bridge = bridge
            self.bridge_pill.set_status(f"桥接 :{bridge.port}", "ok")
            self._log(f"浏览器扩展桥接已开启：http://127.0.0.1:{bridge.port}")
        else:
            self.bridge = None
            self.bridge_pill.set_status("桥接未开", "warn")
            reason = bridge.last_error or "端口被占用"
            self._log(f"⚠ 浏览器扩展桥接未能启动（{reason}），扩展功能不可用。")
            self._set_status("⚠ 浏览器扩展桥接端口被占用，扩展暂时无法连接", "warn")

    def _on_bridge_submit(self, url: str, title: str, raw: dict[str, Any]) -> tuple[bool, str]:
        """工作线程回调：只做校验与入队，UI 操作交给主线程。"""
        url = (url or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            return False, "只支持 http/https 链接"
        with self._bridge_lock:
            if self._pending_bridge_url:
                return True, ""
            self._pending_bridge_url = url
        self.events.put(("bridge", {"url": url, "title": title}))
        return True, ""

    def _on_bridge_cookies(self, cookies: list, raw: dict) -> tuple[bool, str]:
        """扩展送来的 cookies：白名单过滤后写入数据目录，并立即生效。"""
        target = config.default_cookiefile()
        try:
            written, skipped = cookie_util.save(target, cookies)
        except ValueError as exc:
            return False, str(exc)
        except OSError as exc:
            return False, f"写入 cookies 失败：{exc}"

        self.events.put(("cookies", {"path": str(target), "written": written, "skipped": skipped}))
        msg = f"已接收 {written} 条 cookies"
        if skipped:
            msg += f"（忽略 {skipped} 条非白名单/异常项）"
        return True, msg

    def _on_cookies_saved(self, payload: dict) -> None:
        path = payload.get("path") or ""
        written = payload.get("written", 0)
        skipped = payload.get("skipped", 0)

        self.settings["cookiefile"] = path
        save_settings(self.settings)
        self.cookies_input.set_value(path)
        self._show_cookie_pill(True)

        self._log(f"✓ 浏览器扩展已同步 cookies：{written} 条 → {path}")
        if skipped:
            self._log(f"    其中 {skipped} 条因域名不在白名单或内容异常被忽略。")
        self._set_status(f"✓ 已接收 {written} 条 cookies，现在可以下载需要登录的视频了。", "ok")

    def _on_bridge_request(self, payload: dict) -> None:
        url = payload.get("url") or ""
        title = payload.get("title") or ""
        with self._bridge_lock:
            self._pending_bridge_url = None
        self.root.deiconify()
        self.root.lift()
        try:
            self.root.focus_force()
        except tk.TclError:
            pass
        self.url_input.set_value(url)
        self._log(f"来自浏览器扩展：{title or url}")
        if self.busy:
            self._log("当前任务进行中，链接已填入，完成后可手动点击「解析视频」。")
            self._set_status("已接收浏览器链接，请等待当前任务结束。", "warn")
            return
        self.on_parse()

    # ------------------------------------------------------------ 事件循环
    def _poll(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                self._handle_event(kind, payload)
        except queue.Empty:
            pass
        self.root.after(self.POLL_MS, self._poll)

    def _handle_event(self, kind: str, payload: Any) -> None:
        if kind == "env":
            self._apply_env(payload)
        elif kind == "info":
            self._on_parse_done(payload)
        elif kind == "parse_error":
            self._on_parse_error(payload)
        elif kind == "progress":
            self._on_progress(payload)
        elif kind == "log":
            self._log(payload)
        elif kind == "done":
            self._on_download_done(payload)
        elif kind == "thumb":
            self._set_thumbnail(payload)
        elif kind == "bridge":
            self._on_bridge_request(payload)
        elif kind == "cookies":
            self._on_cookies_saved(payload)

    # ------------------------------------------------------------ 日志/状态
    def _log(self, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        tag = "normal"
        stripped = message.lstrip()
        if stripped.startswith("✓"):
            tag = "ok"
        elif stripped.startswith("⚠"):
            tag = "warn"
        elif stripped.startswith("✗"):
            tag = "err"

        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{stamp}] ", "time")
        self.log_text.insert("end", f"{message}\n", tag)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

        self._log_count += 1
        self.log_count_label.configure(text=f"{self._log_count} 条")

    def on_clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")
        self._log_count = 0
        self.log_count_label.configure(text="")

    def on_toggle_log(self) -> None:
        self._log_expanded = not self._log_expanded
        if self._log_expanded:
            self.log_box.grid(row=1, column=0, sticky="nsew")
            self.outer.rowconfigure(4, weight=1)
            self.toggle_log_btn.set_text("收起")
        else:
            self.log_box.grid_forget()
            self.outer.rowconfigure(4, weight=0)
            self.toggle_log_btn.set_text("展开")

    def _set_status(self, text: str, tone: str = "muted") -> None:
        self._status_tone = tone
        self.status_label.configure(text=text, fg=self._tone_fg(tone))

    def _notify(self, message: str, tone: str = "warn", icon: str = "⚠") -> None:
        """无弹窗提示：状态行变色 + 日志留痕。所有校验/错误都走这里。"""
        full = f"{icon} {message}".strip()
        self._set_status(full, tone)
        self._log(full)

    # ------------------------------------------------------------ 交互
    def on_paste(self) -> None:
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            self._log("剪贴板为空或不是文本。")
            return
        self.url_input.set_value(text.strip())
        self._log("已从剪贴板粘贴链接。")

    def on_browse(self) -> None:
        initial = self.dir_input.get_value() or str(config.default_download_dir())
        chosen = filedialog.askdirectory(title="选择保存目录", initialdir=initial)
        if chosen:
            self.dir_input.set_value(chosen)

    def on_pick_cookies(self) -> None:
        current = self.cookies_input.get_value().strip()
        initial_dir = str(Path(current).parent) if current and Path(current).is_file() else str(Path.home())
        chosen = filedialog.askopenfilename(
            title="选择 cookies.txt",
            initialdir=initial_dir,
            filetypes=[("Cookies 文件", "*.txt"), ("所有文件", "*.*")],
        )
        if chosen:
            self.cookies_input.set_value(chosen)
            self.settings["cookiefile"] = chosen
            save_settings(self.settings)
            self._show_cookie_pill(True)
            self._log(f"✓ 已选择 cookies 文件：{chosen}")

    def on_clear_cookies(self) -> None:
        self.cookies_input.set_value("")
        self.settings["cookiefile"] = ""
        save_settings(self.settings)
        self._show_cookie_pill(bool(config.find_cookiefile()))
        self._log("已清除手动指定的 cookies 路径。")

    def _cookiefile(self) -> str | None:
        """返回当前可用的 cookies 路径；没填或文件不存在则返回 None。"""
        raw = self.cookies_input.get_value().strip()
        if raw and Path(raw).is_file():
            return raw
        if raw and not Path(raw).is_file():
            self._log(f"⚠ cookies 文件不存在，已忽略：{raw}")
        return config.find_cookiefile()

    def _sync_quality_state(self) -> None:
        """选了音频格式时，清晰度无意义，禁用下拉。"""
        fmt = self.format_combo.get()
        is_audio = fmt in AUDIO_FORMATS
        if is_audio:
            self.quality_combo.configure(state="disabled")
            self.quality_combo.set("不适用（纯音频）")
        else:
            if self._quality_options:
                self.quality_combo.configure(state="readonly")
                if not self.quality_combo.get() or self.quality_combo.get() in ("请先解析", "不适用（纯音频）"):
                    self.quality_combo.set(self._quality_options[0].label)
            else:
                self.quality_combo.configure(state="disabled")
                self.quality_combo.set("请先解析视频")

    def _set_busy(self, busy: bool, mode: str = "") -> None:
        self.busy = busy
        if busy:
            self.parse_btn.set_state("disabled")
            self.paste_btn.set_state("disabled")
            self.url_input.set_state("disabled")
            self.format_combo.configure(state="disabled")
            self.dir_input.set_state("disabled")
            self.browse_btn.set_state("disabled")
            self.cookies_input.set_state("disabled")
            self.cookies_btn.set_state("disabled")
            self.cookies_clear_btn.set_state("disabled")
            self.download_btn.set_state("disabled")
            if mode == "download":
                self.cancel_btn.set_state("normal")
                self.quality_combo.configure(state="disabled")
            else:
                self.cancel_btn.set_state("disabled")
        else:
            self.parse_btn.set_state("normal")
            self.paste_btn.set_state("normal")
            self.url_input.set_state("normal")
            self.format_combo.configure(state="readonly")
            self.dir_input.set_state("normal")
            self.browse_btn.set_state("normal")
            self.cookies_input.set_state("normal")
            self.cookies_btn.set_state("normal")
            self.cookies_clear_btn.set_state("normal")
            self.cancel_btn.set_state("disabled")
            self._sync_quality_state()
            if self.info:
                self.download_btn.set_state("normal")
            self.open_btn.set_state("normal" if self.last_file else "disabled")

    # ------------------------------------------------------------ 解析
    def on_parse(self) -> None:
        if self.busy:
            return
        raw = self.url_input.get_value()
        if not raw.strip():
            self._notify("请先粘贴视频链接。", "warn")
            return

        self.info = None
        self._quality_options = []
        self._clear_thumbnail()
        self.quality_combo.set("解析中…")
        self.download_btn.set_state("disabled")
        self._set_busy(True, mode="parse")
        self.progress.set_indeterminate()
        self._set_status("正在解析视频信息…", "accent")
        self.metric_label.configure(text="解析中…")
        self._log(f"解析：{raw.strip()}")

        cookies = self._cookiefile()
        if cookies:
            self._log(f"使用 cookies：{cookies}")
        analyzer = Analyzer(cookiefile=cookies)
        self.analyzer = analyzer

        def work() -> None:
            try:
                info = analyzer.parse(raw)
            except RuntimeError as exc:
                self.events.put(("parse_error", str(exc)))
                return
            except Exception as exc:  # noqa: BLE001
                self.events.put(("parse_error", f"解析失败：{exc}"))
                return
            self.events.put(("info", info))
            if info.thumbnail:
                data = self._fetch_thumbnail(info.thumbnail)
                if data:
                    self.events.put(("thumb", data))

        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _fetch_thumbnail(url: str) -> bytes | None:
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0", "Accept": "image/*"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.read(4 * 1024 * 1024)
        except Exception:  # noqa: BLE001
            return None

    def _on_parse_done(self, info: VideoInfo) -> None:
        self.info = info
        self._set_busy(False)
        self.progress.reset()

        self.title_label.configure(text=info.effective_title)
        parts = [f"时长 {human_duration(info.duration)}"]
        if info.qualities:
            parts.append(f"{len(info.qualities)} 档清晰度可选")
        self.meta_label.configure(text="　·　".join(parts))
        self.uploader_label.configure(
            text=f"UP 主 / 频道：{info.uploader}" if info.uploader else ""
        )

        self._quality_options = info.qualities
        labels = [q.label for q in info.qualities]
        self.quality_combo.configure(values=labels)
        self._sync_quality_state()
        if labels and self.format_combo.get() not in AUDIO_FORMATS:
            self.quality_combo.set(labels[0])

        self.download_btn.set_state("normal")
        self._set_status(f"✓ 解析成功，共 {len(labels)} 档清晰度可选。", "ok")
        self.metric_label.configure(text=f"yt-dlp {self._yt_dlp_ver}" if self._yt_dlp_ver else "")
        self._log(f"✓ 标题：{info.effective_title}")
        for q in info.qualities:
            self._log(f"  · {q.label} — {q.size_text}")

        self.settings["last_url"] = self.url_input.get_value().strip()
        save_settings(self.settings)

    def _clear_thumbnail(self) -> None:
        self._thumb_image = None
        self._thumb_raw = None
        self._draw_thumb_placeholder()

    def _on_parse_error(self, message: str) -> None:
        self._set_busy(False)
        self.progress.reset()
        self.quality_combo.set("请先解析视频")
        self.quality_combo.configure(state="disabled")
        self.title_label.configure(text="解析失败")
        self.meta_label.configure(text="请检查链接是否有效，或尝试同步浏览器登录 Cookies 后重试")
        self.uploader_label.configure(text="")
        self._clear_thumbnail()
        self._set_status(f"✗ {message}", "err")
        self.metric_label.configure(text="")
        self._log(f"✗ {message}")

    # ------------------------------------------------------------ 下载
    def _selected_quality(self):
        if not self._quality_options:
            return None
        label = self.quality_combo.get()
        for q in self._quality_options:
            if q.label == label:
                return q
        return self._quality_options[0]

    def on_download(self) -> None:
        if self.busy:
            return
        if not self.info:
            self._notify("请先解析链接。", "warn")
            return

        raw_dir = self.dir_input.get_value().strip()
        if not raw_dir:
            self._notify("请选择保存目录。", "warn")
            return
        try:
            save_dir = ensure_writable_dir(raw_dir)
        except OSError as exc:
            self._notify(f"保存目录不可用：{exc}", "err", "✗")
            return
        self.dir_input.set_value(str(save_dir))

        out_format = self.format_combo.get()
        quality = None if out_format in AUDIO_FORMATS else self._selected_quality()
        if out_format not in AUDIO_FORMATS and quality is None:
            self._notify("请选择清晰度。", "warn")
            return

        if not config.find_ffmpeg():
            self._log(
                "⚠ 未检测到 ffmpeg：无法合并音视频或转换音频格式，"
                "此次下载会在需要合并时失败。建议把 ffmpeg.exe 放到程序同目录。"
            )

        task = DownloadTask(
            url=self.info.url,
            save_dir=save_dir,
            quality=quality,
            out_format=out_format,
            expected_title=self.info.effective_title,
            on_progress=lambda e: self.events.put(("progress", e)),
            on_log=lambda m: self.events.put(("log", m)),
            cookiefile=self._cookiefile(),
        )
        self.task = task
        self.last_file = None
        self.open_btn.set_state("disabled")
        self._set_busy(True, mode="download")
        self.progress.set_indeterminate()
        self._set_status("正在准备下载…", "accent")
        self.metric_label.configure(text="准备中…")

        target = "音频" if out_format in AUDIO_FORMATS else (quality.label if quality else BEST_QUALITY)
        self._log(f"开始下载：{target} → {out_format}，保存到 {save_dir}")

        self.settings["save_dir"] = str(save_dir)
        self.settings["out_format"] = out_format
        save_settings(self.settings)

        def work() -> None:
            result: DownloadResult = task.run()
            self.events.put(("done", result))

        threading.Thread(target=work, daemon=True).start()

    def on_cancel(self) -> None:
        if self.task:
            self.task.cancel()
            self._log("已请求取消，等待当前分片结束后停止…")
            self.cancel_btn.set_state("disabled")
            self._set_status("正在取消…", "warn")

    def _on_progress(self, ev: ProgressEvent) -> None:
        if ev.status == "preparing":
            self.progress.set_indeterminate()
            self._set_status("正在准备下载…", "accent")
            self.metric_label.configure(text="准备中…")
            return
        if ev.status == "merging":
            self.progress.set_indeterminate()
            self._set_status(ev.stage_text or "正在合并音视频…", "accent")
            self.metric_label.configure(text="后处理中…")
            return
        if ev.status == "finished":
            self.progress.set_value(100)
            self.metric_label.configure(text="100%")
            return

        self.progress.set_value(ev.percent)
        left_bits = []
        if ev.stage_text:
            left_bits.append(ev.stage_text)
        if ev.total:
            left_bits.append(f"{human_size(ev.downloaded)} / {human_size(ev.total)}")
        self._set_status("　·　".join(left_bits) if left_bits else "正在下载…", "accent")

        right_bits = [f"{ev.percent:4.1f}%"]
        if ev.speed:
            right_bits.append(human_speed(ev.speed))
        if ev.eta is not None:
            right_bits.append(f"剩余 {human_eta(ev.eta)}")
        self.metric_label.configure(text="　·　".join(right_bits))

    def _on_download_done(self, result: DownloadResult) -> None:
        self.task = None
        self._set_busy(False)

        if result.ok:
            self.last_file = result.filepath
            self.progress.set_value(100)
            name = result.filepath.name if result.filepath else "（未知文件名）"
            self._set_status(f"✓ 下载完成：{name}", "ok")
            self.metric_label.configure(text="100% 完成")
            self._log(f"✓ 下载完成：{result.filepath}")
            self.open_btn.set_state("normal")
            self._log("    点击「打开所在文件夹」可直接定位到该文件。")
        elif result.cancelled:
            self.progress.reset()
            self._set_status("已取消下载。", "warn")
            self.metric_label.configure(text="")
            self._log("⚠ 下载已取消。")
        else:
            self.progress.reset()
            self._set_status(f"✗ {result.error or '下载失败。'}", "err")
            self.metric_label.configure(text="")
            self._log(f"✗ {result.error or '下载失败。'}")

    def on_open_folder(self) -> None:
        if self.last_file and self.last_file.exists():
            open_in_explorer(self.last_file)
            return
        try:
            folder = ensure_writable_dir(self.dir_input.get_value())
        except OSError as exc:
            self._notify(f"目录不可用：{exc}", "err", "✗")
            return
        try:
            open_folder(folder)
        except Exception as exc:  # noqa: BLE001
            self._notify(f"无法打开目录：{exc}", "err", "✗")

    # ------------------------------------------------------------ 缩略图
    def _set_thumbnail(self, data: bytes) -> None:
        try:
            photo = make_rounded_thumbnail(data, size=self.THUMB_SIZE, radius=10)
            self._thumb_raw = data
            self._thumb_image = photo
            self.thumb_canvas.delete("all")
            self.thumb_canvas.create_image(
                self.THUMB_SIZE[0] / 2,
                self.THUMB_SIZE[1] / 2,
                image=photo,
                anchor="center",
            )
        except Exception:  # noqa: BLE001
            return

    # ------------------------------------------------------------ 关闭
    def on_close(self) -> None:
        if self.busy:
            self._log("窗口关闭，正在中止当前任务…")
            if self.task:
                self.task.cancel()
            if self.analyzer:
                self.analyzer.cancel()
        self.settings["last_url"] = self.url_input.get_value().strip()
        self.settings["save_dir"] = self.dir_input.get_value().strip()
        self.settings["out_format"] = self.format_combo.get()
        self.settings["cookiefile"] = self.cookies_input.get_value().strip()
        self.settings["theme"] = self.theme_name
        save_settings(self.settings)
        if self.bridge:
            self.bridge.stop()
        self.root.destroy()


def run() -> None:
    """程序入口：创建窗口并进入主循环。"""
    try:
        from ctypes import windll

        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass

    root = tk.Tk()
    VideoDownloadApp(root)
    root.mainloop()
