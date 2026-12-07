"""现代桌面 UI 主题与自定义控件（纯 tkinter + 可选 Pillow）。

设计语言与浏览器扩展（extension/popup/popup.css）保持统一：
- 主品牌绿 #4aad5f / #5bc372，浅绿底 #e8f6eb
- 浅灰画布 + 1px 细边框纯白卡片（以及对应的深色主题）
- 扁平圆角按钮、聚焦绿框输入框、紧凑状态胶囊、圆角平滑进度条
"""

from __future__ import annotations

import io
import tkinter as tk
from tkinter import font as tkfont
from typing import Any, Callable

# ------------------------------------------------------------------ 主题定义

THEMES: dict[str, dict[str, str]] = {
    "light": {
        "name": "light",
        "bg": "#f3f6f8",
        "card": "#ffffff",
        "card_border": "#e3e9ef",
        "subtle": "#f6f8fa",
        "subtle_hover": "#ebf0f4",
        "divider": "#edf1f5",
        "input_bg": "#f8fafb",
        "input_focus_bg": "#ffffff",
        "input_border": "#d6dfe7",
        "input_disabled_bg": "#f1f4f7",
        "ink": "#1d2b34",
        "ink_2": "#556670",
        "ink_3": "#8a99a3",
        "accent": "#4aad5f",
        "accent_hover": "#3f9c53",
        "accent_press": "#358747",
        "accent_disabled": "#b8dfc1",
        "accent_tint": "#e8f6eb",
        "accent_text": "#246e3c",
        "sec_bg": "#f1f5f8",
        "sec_hover": "#e4ebf0",
        "sec_press": "#d8e2e9",
        "sec_border": "#dce4eb",
        "sec_text": "#2c3d47",
        "sec_disabled_bg": "#f5f7f9",
        "sec_disabled_text": "#adb9c1",
        "danger": "#e55353",
        "danger_hover": "#d34242",
        "danger_tint": "#fdeeee",
        "danger_text": "#b83232",
        "warn": "#d97706",
        "warn_tint": "#fef4e0",
        "warn_text": "#9a5204",
        "ok": "#2e9c4e",
        "ok_tint": "#e8f6eb",
        "ok_text": "#246e3c",
        "neutral_tint": "#edf1f5",
        "neutral_text": "#5c6d77",
        "thumb_bg": "#eef2f6",
        "thumb_icon": "#b4c1ca",
        "track_bg": "#e6ecf1",
        "log_bg": "#f7f9fb",
        "log_border": "#e3e9ef",
        "log_fg": "#2c3d47",
        "log_time": "#8a99a3",
        "scroll_trough": "#f0f3f6",
        "scroll_thumb": "#cbd5de",
        "scroll_thumb_hover": "#aebccb",
    },
    "dark": {
        "name": "dark",
        "bg": "#141a1f",
        "card": "#1c242b",
        "card_border": "#2a353f",
        "subtle": "#222c34",
        "subtle_hover": "#2a3640",
        "divider": "#263039",
        "input_bg": "#171f26",
        "input_focus_bg": "#1b242c",
        "input_border": "#313f4b",
        "input_disabled_bg": "#182026",
        "ink": "#e8eef2",
        "ink_2": "#9db0ba",
        "ink_3": "#70828d",
        "accent": "#52bd6a",
        "accent_hover": "#60cb78",
        "accent_press": "#43a859",
        "accent_disabled": "#2a4734",
        "accent_tint": "#1c3626",
        "accent_text": "#7ee094",
        "sec_bg": "#242f38",
        "sec_hover": "#2d3a45",
        "sec_press": "#354451",
        "sec_border": "#33414d",
        "sec_text": "#dce5eb",
        "sec_disabled_bg": "#1d262d",
        "sec_disabled_text": "#54646f",
        "danger": "#f06565",
        "danger_hover": "#df5252",
        "danger_tint": "#382024",
        "danger_text": "#f69696",
        "warn": "#f59e0b",
        "warn_tint": "#362a14",
        "warn_text": "#fbbf24",
        "ok": "#52bd6a",
        "ok_tint": "#1c3626",
        "ok_text": "#7ee094",
        "neutral_tint": "#242f38",
        "neutral_text": "#9db0ba",
        "thumb_bg": "#212b33",
        "thumb_icon": "#4c5d69",
        "track_bg": "#26323c",
        "log_bg": "#13191e",
        "log_border": "#28333d",
        "log_fg": "#cbd6dd",
        "log_time": "#647682",
        "scroll_trough": "#182027",
        "scroll_thumb": "#34424e",
        "scroll_thumb_hover": "#465867",
    },
}

FONT_FAMILY = "Microsoft YaHei UI"
FONT_MONO = "Consolas"

FONT_XS = (FONT_FAMILY, 8)
FONT_SM = (FONT_FAMILY, 9)
FONT_SM_BOLD = (FONT_FAMILY, 9, "bold")
FONT_MD = (FONT_FAMILY, 10)
FONT_MD_BOLD = (FONT_FAMILY, 10, "bold")
FONT_TITLE = (FONT_FAMILY, 12, "bold")
FONT_BRAND = (FONT_FAMILY, 12, "bold")


# ------------------------------------------------------------------ Windows 标题栏适配

def apply_window_titlebar_theme(root: tk.Tk, dark: bool, caption_hex: str) -> None:
    """在 Windows 10/11 上将原生标题栏颜色与主题同步（失败静默忽略）。"""
    try:
        import ctypes

        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        if not hwnd:
            hwnd = root.winfo_id()

        dwmapi = ctypes.windll.dwmapi
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        use_dark = ctypes.c_int(1 if dark else 0)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(use_dark), ctypes.sizeof(use_dark))

        # DWMWA_CAPTION_COLOR = 35 (COLORREF = 0x00BBGGRR)
        h = caption_hex.lstrip("#")
        if len(h) == 6:
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            colorref = ctypes.c_int((b << 16) | (g << 8) | r)
            dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(colorref), ctypes.sizeof(colorref))
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ 绘图工具

def draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    **kwargs: Any,
) -> int:
    """在 Canvas 上绘制平滑圆角矩形。"""
    r = max(0.0, min(radius, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    if r <= 0.5:
        return canvas.create_rectangle(x1, y1, x2, y2, **kwargs)
    pts = [
        x1 + r, y1,
        x1 + r, y1,
        x2 - r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, splinesteps=16, **kwargs)


def make_rounded_thumbnail(
    data: bytes,
    size: tuple[int, int] = (192, 108),
    radius: int = 10,
) -> Any:
    """将图片字节流居中裁切为 16:9 并添加抗锯齿圆角，返回 ImageTk.PhotoImage。"""
    from PIL import Image, ImageDraw, ImageOps, ImageTk

    w, h = size
    img = Image.open(io.BytesIO(data)).convert("RGBA")
    img = ImageOps.fit(img, (w, h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))

    # 2x 超采样圆角蒙版，边缘顺滑无锯齿
    scale = 2
    mask = Image.new("L", (w * scale, h * scale), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle(
        (0, 0, w * scale - 1, h * scale - 1),
        radius=radius * scale,
        fill=255,
    )
    mask = mask.resize((w, h), Image.Resampling.LANCZOS)
    img.putalpha(mask)
    return ImageTk.PhotoImage(img)


# ------------------------------------------------------------------ 卡片容器

class Card(tk.Frame):
    """1px 细边框圆润视觉分区卡片。"""

    def __init__(
        self,
        parent: tk.Misc,
        theme: dict[str, str],
        padx: int = 16,
        pady: int = 14,
    ) -> None:
        super().__init__(
            parent,
            bg=theme["card"],
            highlightthickness=1,
            highlightbackground=theme["card_border"],
            highlightcolor=theme["card_border"],
            bd=0,
        )
        self.body = tk.Frame(self, bg=theme["card"], bd=0)
        self.body.pack(fill="both", expand=True, padx=padx, pady=pady)

    def apply_theme(self, theme: dict[str, str]) -> None:
        self.configure(
            bg=theme["card"],
            highlightbackground=theme["card_border"],
            highlightcolor=theme["card_border"],
        )
        self.body.configure(bg=theme["card"])


# ------------------------------------------------------------------ 圆角按钮

class RoundedButton(tk.Canvas):
    """支持 primary / secondary / ghost / danger 四种样式的圆角扁平按钮。"""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        theme: dict[str, str],
        command: Callable[[], None] | None = None,
        *,
        variant: str = "secondary",
        height: int = 34,
        min_width: int = 72,
        padx: int = 16,
        radius: int = 8,
        font: tuple[Any, ...] | None = None,
        state: str = "normal",
        parent_bg_key: str = "card",
    ) -> None:
        self._text = text
        self._theme = theme
        self._command = command
        self._variant = variant
        self._height = height
        self._min_width = min_width
        self._padx = padx
        self._radius = radius
        self._font = font or (FONT_SM_BOLD if variant == "primary" else FONT_SM)
        self._state = state
        self._parent_bg_key = parent_bg_key
        self._hovered = False
        self._pressed = False

        width = self._compute_width()
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=theme[parent_bg_key],
            highlightthickness=0,
            bd=0,
            cursor="hand2" if state == "normal" else "",
        )
        self._redraw()

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Configure>", lambda _e: self._redraw())

    def _compute_width(self) -> int:
        f = tkfont.Font(font=self._font)
        return max(self._min_width, f.measure(self._text) + self._padx * 2)

    def _colors(self) -> tuple[str, str, str]:
        """返回 (fill, outline, text_color)。"""
        t = self._theme
        disabled = self._state != "normal"

        if self._variant == "primary":
            if disabled:
                return t["accent_disabled"], t["accent_disabled"], "#ffffff"
            if self._pressed:
                return t["accent_press"], t["accent_press"], "#ffffff"
            if self._hovered:
                return t["accent_hover"], t["accent_hover"], "#ffffff"
            return t["accent"], t["accent"], "#ffffff"

        if self._variant == "danger":
            if disabled:
                return t["sec_disabled_bg"], t["sec_disabled_bg"], t["sec_disabled_text"]
            if self._pressed:
                return t["danger_hover"], t["danger_hover"], "#ffffff"
            if self._hovered:
                return t["danger"], t["danger"], "#ffffff"
            return t["danger_tint"], t["danger_tint"], t["danger_text"]

        if self._variant == "ghost":
            bg = t[self._parent_bg_key]
            if disabled:
                return bg, bg, t["sec_disabled_text"]
            if self._pressed:
                return t["sec_press"], t["sec_press"], t["ink"]
            if self._hovered:
                return t["subtle_hover"], t["subtle_hover"], t["ink"]
            return bg, bg, t["ink_2"]

        # secondary
        if disabled:
            return t["sec_disabled_bg"], t["divider"], t["sec_disabled_text"]
        if self._pressed:
            return t["sec_press"], t["sec_border"], t["sec_text"]
        if self._hovered:
            return t["sec_hover"], t["sec_border"], t["sec_text"]
        return t["sec_bg"], t["sec_border"], t["sec_text"]

    def _redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), int(self.cget("width")))
        h = max(self.winfo_height(), int(self.cget("height")))
        fill, outline, fg = self._colors()
        draw_rounded_rect(
            self, 1, 1, w - 1, h - 1, self._radius,
            fill=fill, outline=outline, width=1,
        )
        self.create_text(
            w / 2, h / 2,
            text=self._text,
            fill=fg,
            font=self._font,
            anchor="center",
        )

    def _on_enter(self, _e: Any) -> None:
        if self._state == "normal":
            self._hovered = True
            self._redraw()

    def _on_leave(self, _e: Any) -> None:
        self._hovered = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _e: Any) -> None:
        if self._state == "normal":
            self._pressed = True
            self._redraw()

    def _on_release(self, e: Any) -> None:
        was_pressed = self._pressed
        self._pressed = False
        self._redraw()
        if was_pressed and self._state == "normal" and self._command:
            if 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
                self._command()

    def set_state(self, state: str) -> None:
        self._state = state
        if state != "normal":
            self._hovered = False
            self._pressed = False
        super().configure(cursor="hand2" if state == "normal" else "")
        self._redraw()

    def set_text(self, text: str) -> None:
        self._text = text
        super().configure(width=self._compute_width())
        self._redraw()

    def apply_theme(self, theme: dict[str, str]) -> None:
        self._theme = theme
        super().configure(bg=theme[self._parent_bg_key])
        self._redraw()


# ------------------------------------------------------------------ 聚焦高亮输入框

class InputBox(tk.Frame):
    """1px 细边框输入框，聚焦时边框变品牌绿，支持占位符提示。"""

    def __init__(
        self,
        parent: tk.Misc,
        theme: dict[str, str],
        textvariable: tk.StringVar,
        *,
        placeholder: str = "",
        font: tuple[Any, ...] = FONT_SM,
        height: int = 34,
    ) -> None:
        self._theme = theme
        self._var = textvariable
        self._placeholder = placeholder
        self._focused = False
        self._disabled = False
        self._showing_placeholder = False

        super().__init__(
            parent,
            bg=theme["input_bg"],
            highlightthickness=1,
            highlightbackground=theme["input_border"],
            highlightcolor=theme["accent"],
            bd=0,
            height=height,
        )
        self.pack_propagate(False)

        self.entry = tk.Entry(
            self,
            textvariable=self._var,
            font=font,
            bg=theme["input_bg"],
            fg=theme["ink"],
            insertbackground=theme["ink"],
            disabledbackground=theme["input_disabled_bg"],
            disabledforeground=theme["ink_3"],
            selectbackground=theme["accent"],
            selectforeground="#ffffff",
            relief="flat",
            bd=0,
            highlightthickness=0,
        )
        self.entry.pack(fill="both", expand=True, padx=10, pady=5)

        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        self._var.trace_add("write", self._on_var_write)
        self._refresh_placeholder()

    def _on_var_write(self, *_args: Any) -> None:
        if self._showing_placeholder and self._var.get() != self._placeholder:
            self._showing_placeholder = False
            self.entry.configure(fg=self._theme["ink"])

    def _refresh_placeholder(self) -> None:
        if not self._placeholder or self._focused or self._disabled:
            return
        if not self._var.get():
            self._showing_placeholder = True
            self._var.set(self._placeholder)
            self.entry.configure(fg=self._theme["ink_3"])

    def _clear_placeholder(self) -> None:
        if self._showing_placeholder:
            self._showing_placeholder = False
            self._var.set("")
            self.entry.configure(fg=self._theme["ink"])

    def _on_focus_in(self, _e: Any) -> None:
        self._focused = True
        self._clear_placeholder()
        self._sync_colors()

    def _on_focus_out(self, _e: Any) -> None:
        self._focused = False
        self._refresh_placeholder()
        self._sync_colors()

    def get_value(self) -> str:
        if self._showing_placeholder:
            return ""
        return self._var.get()

    def set_value(self, text: str) -> None:
        self._clear_placeholder()
        self._var.set(text)
        if not text:
            self._refresh_placeholder()
        else:
            self.entry.configure(fg=self._theme["ink"])

    def set_state(self, state: str) -> None:
        self._disabled = state != "normal"
        if self._disabled and self._showing_placeholder:
            self.entry.configure(state="normal")
            self._clear_placeholder()
        self.entry.configure(state=state)
        if not self._disabled:
            self._refresh_placeholder()
        self._sync_colors()

    def _sync_colors(self) -> None:
        t = self._theme
        if self._disabled:
            bg = t["input_disabled_bg"]
            border = t["divider"]
        elif self._focused:
            bg = t["input_focus_bg"]
            border = t["accent"]
        else:
            bg = t["input_bg"]
            border = t["input_border"]
        self.configure(bg=bg, highlightbackground=border, highlightcolor=t["accent"])
        self.entry.configure(
            bg=bg,
            fg=t["ink_3"] if self._showing_placeholder else t["ink"],
            insertbackground=t["ink"],
            disabledbackground=t["input_disabled_bg"],
            disabledforeground=t["ink_3"],
            selectbackground=t["accent"],
        )

    def apply_theme(self, theme: dict[str, str]) -> None:
        self._theme = theme
        self._sync_colors()


# ------------------------------------------------------------------ 状态胶囊

class StatusPill(tk.Canvas):
    """顶部栏紧凑状态徽章（圆点 + 短标签）。"""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        theme: dict[str, str],
        *,
        tone: str = "neutral",   # neutral / ok / warn / danger
        parent_bg_key: str = "bg",
        command: Callable[[], None] | None = None,
    ) -> None:
        self._text = text
        self._theme = theme
        self._tone = tone
        self._parent_bg_key = parent_bg_key
        self._command = command
        self._hovered = False
        self._font = FONT_XS
        self._height = 24

        super().__init__(
            parent,
            width=self._compute_width(),
            height=self._height,
            bg=theme[parent_bg_key],
            highlightthickness=0,
            bd=0,
            cursor="hand2" if command else "",
        )
        self._redraw()
        if command:
            self.bind("<Enter>", self._on_enter)
            self.bind("<Leave>", self._on_leave)
            self.bind("<ButtonRelease-1>", lambda _e: command())

    def _compute_width(self) -> int:
        f = tkfont.Font(font=self._font)
        return max(54, f.measure(self._text) + 28)

    def _tone_colors(self) -> tuple[str, str, str]:
        t = self._theme
        if self._tone == "ok":
            return t["ok_tint"], t["ok"], t["ok_text"]
        if self._tone == "warn":
            return t["warn_tint"], t["warn"], t["warn_text"]
        if self._tone == "danger":
            return t["danger_tint"], t["danger"], t["danger_text"]
        return (
            t["subtle_hover"] if self._hovered else t["neutral_tint"],
            t["ink_3"],
            t["accent_text"] if self._hovered and self._command else t["neutral_text"],
        )

    def _redraw(self) -> None:
        self.delete("all")
        w = self._compute_width()
        h = self._height
        super().configure(width=w)
        bg, dot, fg = self._tone_colors()
        draw_rounded_rect(self, 0, 0, w, h, h / 2, fill=bg, outline="")
        if self._tone != "neutral" or not self._command:
            r = 3
            cx = 11
            cy = h / 2
            self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=dot, outline="")
            self.create_text(20, cy, text=self._text, fill=fg, font=self._font, anchor="w")
        else:
            self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=self._font, anchor="center")

    def _on_enter(self, _e: Any) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _e: Any) -> None:
        self._hovered = False
        self._redraw()

    def set_status(self, text: str, tone: str = "neutral") -> None:
        self._text = text
        self._tone = tone
        self._redraw()

    def apply_theme(self, theme: dict[str, str]) -> None:
        self._theme = theme
        super().configure(bg=theme[self._parent_bg_key])
        self._redraw()


# ------------------------------------------------------------------ 现代圆角进度条

class ModernProgressBar(tk.Canvas):
    """8px 圆角进度条，支持确定进度与平滑滑动不确定动画。"""

    def __init__(
        self,
        parent: tk.Misc,
        theme: dict[str, str],
        *,
        height: int = 8,
        parent_bg_key: str = "card",
    ) -> None:
        self._theme = theme
        self._height = height
        self._parent_bg_key = parent_bg_key
        self._mode = "determinate"
        self._value = 0.0
        self._phase = 0.0
        self._anim_job: str | None = None

        super().__init__(
            parent,
            height=height,
            bg=theme[parent_bg_key],
            highlightthickness=0,
            bd=0,
        )
        self.bind("<Configure>", lambda _e: self._redraw())

    def set_value(self, percent: float) -> None:
        self._stop_anim()
        self._mode = "determinate"
        self._value = max(0.0, min(100.0, float(percent)))
        self._redraw()

    def set_indeterminate(self) -> None:
        if self._mode == "indeterminate" and self._anim_job:
            return
        self._mode = "indeterminate"
        self._phase = 0.0
        self._tick()

    def reset(self) -> None:
        self._stop_anim()
        self._mode = "determinate"
        self._value = 0.0
        self._redraw()

    def _stop_anim(self) -> None:
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except tk.TclError:
                pass
            self._anim_job = None

    def _tick(self) -> None:
        if self._mode != "indeterminate":
            return
        self._phase = (self._phase + 0.025) % 1.35
        self._redraw()
        self._anim_job = self.after(22, self._tick)

    @staticmethod
    def _draw_pill(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, fill: str) -> None:
        h = y2 - y1
        if x2 - x1 <= h:
            canvas.create_oval(x1, y1, x1 + h, y2, fill=fill, outline="")
            return
        r = h / 2.0
        canvas.create_oval(x1, y1, x1 + h, y2, fill=fill, outline="")
        canvas.create_oval(x2 - h, y1, x2, y2, fill=fill, outline="")
        canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline="")

    def _redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 20)
        h = self._height
        self._draw_pill(self, 0, 0, w, h, self._theme["track_bg"])

        if self._mode == "determinate":
            if self._value <= 0:
                return
            fill_w = max(h, w * (self._value / 100.0))
            self._draw_pill(self, 0, 0, min(w, fill_w), h, self._theme["accent"])
        else:
            bar_w = max(h * 3, w * 0.28)
            x1 = (self._phase - 0.30) * w
            x2 = x1 + bar_w
            cx1 = max(0.0, x1)
            cx2 = min(float(w), x2)
            if cx2 - cx1 >= h:
                self._draw_pill(self, cx1, 0, cx2, h, self._theme["accent"])

    def apply_theme(self, theme: dict[str, str]) -> None:
        self._theme = theme
        super().configure(bg=theme[self._parent_bg_key])
        self._redraw()
