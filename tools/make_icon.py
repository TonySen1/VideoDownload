"""生成 VideoDownload 的程序图标（多尺寸 .ico，双色现代扁平风格）。

同时输出浏览器扩展需要的 PNG 图标，保证扩展与桌面程序同源、风格一致。

用法：
    .venv\\Scripts\\python.exe tools\\make_icon.py

设计思路（在 1024×1024 超采样画布上绘制，最后逐级 LANCZOS 缩小）：
    1. 圆角底板    —— 深松石墨绿 (#1A2C26) + 右下柔和斜切面 (#13221D)
    2. 极细轮廓环  —— 品牌翡翠绿微光内描边，确保深色任务栏上边界清晰
    3. 下载箭头    —— 圆角竖杆 + 圆角倒三角，品牌翡翠绿 (#52CF72)
    4. 底部托盘    —— 胶囊圆角托盘，纯净柔白 (#F2FCF6)
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "videodownload.ico"
PREVIEW = ROOT / "assets" / "videodownload-preview.png"
EXT_ICON_DIR = ROOT / "extension" / "icons"
EXT_ICON_SIZES = [16, 48, 128]      # manifest 里声明的那三档

SIZES = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]

BASE = 1024          # 主绘制画布

# 双色现代风配色（与新版桌面端 / 浏览器扩展绿系主题统一）
BG_MAIN = (26, 44, 38, 255)         # #1A2C26 深松石墨绿
BG_SPLIT = (19, 34, 29, 255)        # #13221D 右下斜切深面
RIM_GREEN = (79, 209, 115, 255)     # #4FD173 细轮廓微光
ARROW_GREEN = (82, 207, 114, 255)   # #52CF72 品牌翡翠绿
TRAY_WHITE = (242, 252, 246, 255)   # #F2FCF6 柔白薄荷


def _rounded_mask(size: int, radius: int, pad: int = 0) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [pad, pad, size - 1 - pad, size - 1 - pad],
        radius=radius,
        fill=255,
    )
    return mask


def _smooth_arrow_mask(size: int, y_shift: float = 0.005) -> tuple[Image.Image, Image.Image]:
    """返回 (arrow_mask, tray_mask)，采用圆润现代几何比例。"""
    s = size
    cx = s / 2.0

    # --- 1. 箭头（圆头竖杆 + 圆角倒三角） ---
    arrow = Image.new("L", (s, s), 0)
    ad = ImageDraw.Draw(arrow)

    stem_w = s * 0.145
    stem_top = s * (0.215 + y_shift)
    stem_bot = s * (0.565 + y_shift)
    ad.rounded_rectangle(
        [cx - stem_w / 2, stem_top, cx + stem_w / 2, stem_bot],
        radius=stem_w / 2,
        fill=255,
    )

    head_half = s * 0.235
    head_y = s * (0.465 + y_shift)
    tip_y = s * (0.695 + y_shift)
    corner_r = s * 0.042

    p_left = (cx - head_half + corner_r, head_y + corner_r * 0.55)
    p_right = (cx + head_half - corner_r, head_y + corner_r * 0.55)
    p_tip = (cx, tip_y - corner_r * 0.85)

    ad.polygon([p_left, p_right, p_tip], fill=255)
    for px, py in (p_left, p_right, p_tip):
        ad.ellipse([px - corner_r, py - corner_r, px + corner_r, py + corner_r], fill=255)
    for (x1, y1), (x2, y2) in ((p_left, p_right), (p_right, p_tip), (p_tip, p_left)):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * corner_r, dx / length * corner_r
        ad.polygon(
            [
                (x1 + nx, y1 + ny),
                (x2 + nx, y2 + ny),
                (x2 - nx, y2 - ny),
                (x1 - nx, y1 - ny),
            ],
            fill=255,
        )

    # --- 2. 底部托盘 ---
    tray = Image.new("L", (s, s), 0)
    td = ImageDraw.Draw(tray)
    tray_w = s * 0.56
    tray_h = s * 0.088
    tray_y = s * (0.755 + y_shift)
    td.rounded_rectangle(
        [cx - tray_w / 2, tray_y, cx + tray_w / 2, tray_y + tray_h],
        radius=tray_h / 2,
        fill=255,
    )

    return arrow, tray


def draw_icon(size: int = BASE) -> Image.Image:
    s = size
    pad = int(s * 0.035)
    radius = int((s - 2 * pad) * 0.24)
    canvas = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    mask = _rounded_mask(s, radius, pad=pad)

    # 1. 双色圆角底板（深墨绿主色 + 右下柔和斜切面）
    base_layer = Image.new("RGBA", (s, s), BG_MAIN)
    split_layer = Image.new("RGBA", (s, s), BG_SPLIT)
    split_mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(split_mask).polygon(
        [(s, int(s * 0.22)), (s, s), (int(s * 0.18), s)],
        fill=255,
    )
    body = Image.composite(split_layer, base_layer, split_mask)

    # 2. 品牌绿微光内描边（深色任务栏也能清晰辨认轮廓）
    eroded = mask.filter(ImageFilter.MinFilter(7))
    ring = ImageChops.subtract(mask, eroded)
    body = Image.composite(
        Image.new("RGBA", (s, s), RIM_GREEN),
        body,
        ring.point(lambda v: int(v * 0.28)),
    )
    canvas.paste(body, (0, 0), mask)

    # 3. 双色核心图形：品牌翡翠绿箭头 + 柔白托盘
    arrow_mask, tray_mask = _smooth_arrow_mask(s, y_shift=0.005)
    canvas.paste(Image.new("RGBA", (s, s), ARROW_GREEN), (0, 0), arrow_mask)
    canvas.paste(Image.new("RGBA", (s, s), TRAY_WHITE), (0, 0), tray_mask)

    return canvas


def build() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    master = draw_icon(BASE)

    master.resize((256, 256), Image.Resampling.LANCZOS).save(
        OUT, format="ICO", sizes=[(n, n) for n in SIZES]
    )
    master.resize((512, 512), Image.Resampling.LANCZOS).save(PREVIEW, format="PNG")

    # 浏览器扩展图标：直接复用同一份绘制结果，避免两套 logo
    EXT_ICON_DIR.mkdir(parents=True, exist_ok=True)
    for n in EXT_ICON_SIZES:
        master.resize((n, n), Image.Resampling.LANCZOS).save(EXT_ICON_DIR / f"icon{n}.png")

    print(f"已生成 {OUT}")
    print(f"尺寸：{', '.join(str(n) for n in SIZES)}")
    print(f"预览：{PREVIEW}")
    print(f"扩展图标：{EXT_ICON_DIR}\\icon{{{','.join(map(str, EXT_ICON_SIZES))}}}.png")


if __name__ == "__main__":
    build()
