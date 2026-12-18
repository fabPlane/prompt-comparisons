#!/usr/bin/env python3
"""
Clean, minimal data-comparison video for the USB-C PD Hub benchmark.
Just reports the measured numbers across tscircuit, KiCad, and fabPlane.
No "winner" labels, no takeaways, no PR numbers.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_timelapse as rt

W, H = 1080, 1350
FPS = 30

BG = (11, 20, 16)             # #0B1410
CARD_BG = (17, 30, 25)        # #111E19
CARD_BORDER = (40, 66, 56)    # #284238
ROW_DIV = (30, 50, 42)
TEXT_MAIN = (242, 247, 244)
TEXT_MUTED = (146, 179, 165)
TEXT_DIM = (108, 138, 126)

COL_FAB = (120, 224, 168)     # #78E0A8 fabPlane emerald
COL_KICAD = (108, 174, 248)   # #6CAEF8 KiCad blue
COL_TSC = (224, 146, 104)     # #E09268 tscircuit amber
BAR_TRACK = (26, 44, 37)

DEFAULT_ICON = Path(os.environ.get("FABPLANE_ICON", ""))
FAB_PCB = Path(__file__).resolve().parent.parent / "pd-hub/design/board.kicad_pcb"
OUT_MP4 = Path(__file__).resolve().parent.parent / "pd-hub/media/pd-hub-numbers.mp4"

FONT_PATHS = rt.FONT_PATHS


def font(style: str, size: int) -> ImageFont.FreeTypeFont:
    p = FONT_PATHS.get(style, FONT_PATHS["regular"])
    return ImageFont.truetype(p, size) if os.path.exists(p) else ImageFont.load_default()


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def draw_chrome(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    icon: Image.Image | None,
    section_label: str,
    footer_note: str,
    scene_idx: int,
    scene_count: int = 4,
) -> None:
    pad_x = 64
    if icon is not None:
        ic = icon.resize((42, 42), Image.Resampling.LANCZOS)
        canvas.paste(ic, (pad_x, 42), ic if ic.mode == "RGBA" else None)
        bx = pad_x + 54
    else:
        bx = pad_x

    draw.text((bx, 45), "fabPlane", font=font("bold", 32), fill=COL_FAB)
    tag = "GPT-6.3 Astra / High"
    f_tag = font("medium", 24)
    draw.text((W - pad_x - draw.textlength(tag, font=f_tag), 49), tag, font=f_tag, fill=TEXT_MUTED)

    # Title + section subtitle
    f_title = font("heavy", 58)
    title = "USB-C PD Hub"
    draw.text(((W - draw.textlength(title, font=f_title)) / 2, 118), title, font=f_title, fill=TEXT_MAIN)

    f_sub = font("semibold", 26)
    draw.text(((W - draw.textlength(section_label, font=f_sub)) / 2, 194), section_label, font=f_sub, fill=COL_FAB)

    # Footer note + subtle scene progress dots
    f_foot = font("regular", 22)
    draw.text(((W - draw.textlength(footer_note, font=f_foot)) / 2, H - 96), footer_note, font=f_foot, fill=TEXT_DIM)

    dot_r = 5
    dot_gap = 22
    total_dw = scene_count * (2 * dot_r) + (scene_count - 1) * dot_gap
    dx = (W - total_dw) / 2
    dy = H - 46
    for i in range(scene_count):
        col = COL_FAB if i == scene_idx else BAR_TRACK
        draw.ellipse([dx, dy - dot_r, dx + 2 * dot_r, dy + dot_r], fill=col)
        dx += 2 * dot_r + dot_gap


def draw_bar_group(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    w: int,
    heading: str,
    rows: list[tuple[str, float, str, tuple[int, int, int]]],
    max_val: float,
    anim: float,
    row_h: int = 74,
) -> int:
    # Card container
    top_h = 74 if row_h < 70 else 84
    card_h = top_h + len(rows) * row_h + 14
    draw.rounded_rectangle([x, y, x + w, y + card_h], radius=18, fill=CARD_BG, outline=CARD_BORDER, width=2)

    draw.text((x + 32, y + 20), heading, font=font("bold", 26 if row_h < 70 else 28), fill=TEXT_MAIN)

    f_lbl = font("semibold", 24 if row_h < 70 else 25)
    f_val = font("mono_bold", 24 if row_h < 70 else 25)

    lbl_w = 148
    val_w = 170
    bar_x0 = x + 32 + lbl_w
    bar_w = w - 64 - lbl_w - val_w - 18
    ry = y + top_h

    for label, val, val_str, col in rows:
        draw.text((x + 32, ry + 10), label, font=f_lbl, fill=TEXT_MAIN if label == "fabPlane" else TEXT_MUTED)
        # Track
        by0 = ry + 14
        by1 = ry + 34
        draw.rounded_rectangle([bar_x0, by0, bar_x0 + bar_w, by1], radius=10, fill=BAR_TRACK)
        frac = min(1.0, max(0.0, (val / max_val) * anim))
        fw = max(12, int(bar_w * frac)) if (val > 0 and anim > 0.02) else 0
        if fw > 0:
            draw.rounded_rectangle([bar_x0, by0, bar_x0 + fw, by1], radius=10, fill=col)

        vw = draw.textlength(val_str, font=f_val)
        draw.text((x + w - 32 - vw, ry + 10), val_str, font=f_val, fill=TEXT_MAIN if label == "fabPlane" else TEXT_MUTED)
        ry += row_h

    return y + card_h


def scene_time_cost(anim: float, icon: Image.Image | None) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)
    draw_chrome(canvas, draw, icon, "100 × 80 mm  ·  4 layers  ·  Runtime & Cost", "Same prompt  ·  Same model  ·  Same token pricing", 0)

    pad_x = 64
    card_w = W - 2 * pad_x
    e = ease_out_cubic(anim)

    y = draw_bar_group(
        draw, pad_x, 278, card_w, "Runtime (minutes)",
        [
            ("fabPlane", 26.3, "26.3 min", COL_FAB),
            ("KiCad", 35.4, "35.4 min", COL_KICAD),
            ("tscircuit", 44.9, "44.9 min", COL_TSC),
        ],
        max_val=48.0, anim=e,
    )

    y = draw_bar_group(
        draw, pad_x, y + 40, card_w, "Estimated token cost (USD)",
        [
            ("fabPlane", 8.60, "$8.60", COL_FAB),
            ("KiCad", 13.19, "$13.19", COL_KICAD),
            ("tscircuit", 19.31, "$19.31", COL_TSC),
        ],
        max_val=21.0, anim=e,
    )

    # Compact token note
    f_note = font("regular", 22)
    t_str = "fabPlane tokens: 14.08M input (13.92M cached) · 44.5k output"
    draw.text(((W - draw.textlength(t_str, font=f_note)) / 2, y + 42), t_str, font=f_note, fill=TEXT_MUTED)
    return canvas


def scene_gerber_table(anim: float, icon: Image.Image | None) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)
    draw_chrome(canvas, draw, icon, "Board & Independent Gerber Check", "Scored with Michael W.'s independent Gerber checker", 1)

    pad_x = 64
    card_x, card_y = pad_x, 278
    card_w, card_h = W - 2 * pad_x, 860
    draw.rounded_rectangle([card_x, card_y, card_x + card_w, card_y + card_h], radius=18, fill=CARD_BG, outline=CARD_BORDER, width=2)

    cols = [card_x + 36, card_x + 485, card_x + 685, card_x + 885]
    headers = ["Metric", "tscircuit", "KiCad", "fabPlane"]
    h_cols = [TEXT_MUTED, COL_TSC, COL_KICAD, COL_FAB]
    f_hdr = font("bold", 26)
    hy = card_y + 34
    for i, (h_txt, col) in enumerate(zip(headers, h_cols)):
        if i == 0:
            draw.text((cols[i], hy), h_txt, font=f_hdr, fill=col)
        else:
            tw = draw.textlength(h_txt, font=f_hdr)
            draw.text((cols[i] - tw / 2, hy), h_txt, font=f_hdr, fill=col)

    draw.line([(card_x + 28, hy + 52), (card_x + card_w - 28, hy + 52)], fill=CARD_BORDER, width=2)

    rows = [
        ("Parts (total)", "310", "305", "290"),
        ("Nets", "249", "235", "284"),
        ("Total vias", "635", "841", "822"),
        ("Ground vias", "7", "297", "255"),
        ("Via drill size", "0.20 mm", "0.15 mm", "0.20 mm"),
        ("Opens / Shorts", "0 / 0", "0 / 0", "0 / 0"),
        ("JLCPCB limits not met", "0", "2", "3"),
        ("45 W 100 nF in/out caps", "Fitted", "Left out", "Left out"),
    ]

    f_key = font("semibold", 25)
    f_val = font("mono_bold", 25)
    ry = hy + 82
    row_step = 88

    n_vis = max(1, min(len(rows), int(ease_out_cubic(anim) * len(rows) + 0.99)))
    for idx, (k, v_tsc, v_kc, v_fp) in enumerate(rows[:n_vis]):
        draw.text((cols[0], ry), k, font=f_key, fill=TEXT_MAIN)
        for ci, val in enumerate((v_tsc, v_kc, v_fp), start=1):
            tw = draw.textlength(val, font=f_val)
            c = TEXT_MAIN if ci == 3 else TEXT_MUTED
            draw.text((cols[ci] - tw / 2, ry), val, font=f_val, fill=c)
        if idx < len(rows) - 1:
            draw.line([(card_x + 28, ry + 54), (card_x + card_w - 28, ry + 54)], fill=ROW_DIV, width=1)
        ry += row_step

    return canvas


def scene_electrical(anim: float, icon: Image.Image | None) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)
    draw_chrome(canvas, draw, icon, "Layout & High-Speed Measurements", "Measured from board & Gerber files  ·  No hardware testing", 2)

    pad_x = 64
    card_w = W - 2 * pad_x
    e = ease_out_cubic(anim)

    y = draw_bar_group(
        draw, pad_x, 260, card_w, "Cap GND pad → nearest GND via (median)",
        [
            ("fabPlane", 0.05, "0.05 mm", COL_FAB),
            ("KiCad", 0.05, "0.05 mm", COL_KICAD),
            ("tscircuit", 14.7, "14.7 mm", COL_TSC),
        ],
        max_val=15.5, anim=e, row_h=60,
    )

    y = draw_bar_group(
        draw, pad_x, y + 22, card_w, "Hub cap → supply pin (median)",
        [
            ("fabPlane", 2.11, "2.11 mm", COL_FAB),
            ("KiCad", 1.45, "1.45 mm", COL_KICAD),
            ("tscircuit", 2.94, "2.94 mm", COL_TSC),
        ],
        max_val=3.2, anim=e, row_h=60,
    )

    y = draw_bar_group(
        draw, pad_x, y + 22, card_w, "5 Gb/s pair length diff, end-to-end (worst)",
        [
            ("fabPlane", 6.02, "6.02 mm", COL_FAB),
            ("KiCad", 0.56, "0.56 mm", COL_KICAD),
            ("tscircuit", 5.24, "5.24 mm", COL_TSC),
        ],
        max_val=6.5, anim=e, row_h=60,
    )

    return canvas


def scene_board_summary(board_panel: Image.Image, icon: Image.Image | None) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)
    draw_chrome(canvas, draw, icon, "fabPlane  ·  100 × 80 mm  ·  4 layers", "Prototype  ·  Hardware untested", 3)

    pad_x = 64
    zone_w, zone_h = W - 2 * pad_x, 760
    bi = board_panel.convert("RGB")
    if bi.width > zone_w or bi.height > zone_h:
        bi = bi.copy()
        bi.thumbnail((zone_w, zone_h), Image.Resampling.LANCZOS)
    bx = pad_x + (zone_w - bi.width) // 2
    by = 250 + (zone_h - bi.height) // 2
    canvas.paste(bi, (bx, by))
    draw.rectangle([bx, by, bx + bi.width, by + bi.height], outline=CARD_BORDER, width=2)

    # Clean bottom stat strip
    s1 = "26.3 min   ·   $8.60   ·   290 parts   ·   822 vias"
    s2 = "0 opens   ·   0 shorts   ·   3 JLCPCB limits not met"
    f1 = font("bold", 30)
    f2 = font("medium", 26)
    draw.text(((W - draw.textlength(s1, font=f1)) / 2, 1054), s1, font=f1, fill=TEXT_MAIN)
    draw.text(((W - draw.textlength(s2, font=f2)) / 2, 1106), s2, font=f2, fill=COL_FAB)

    return canvas


def main() -> None:
    icon = Image.open(DEFAULT_ICON).convert("RGBA") if DEFAULT_ICON.exists() else None
    geom = rt.parse_kicad_pcb(FAB_PCB)
    board_panel = rt.render_board_panel(geom, W - 128, 760)

    # Save one preview PNG per scene for quick visual verification
    prev_dir = OUT_MP4.parent / "numbers-frames"
    prev_dir.mkdir(parents=True, exist_ok=True)
    scene_time_cost(1.0, icon).save(prev_dir / "s1_time_cost.png")
    scene_gerber_table(1.0, icon).save(prev_dir / "s2_gerber.png")
    scene_electrical(1.0, icon).save(prev_dir / "s3_electrical.png")
    scene_board_summary(board_panel, icon).save(prev_dir / "s4_board.png")

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "fast",
        "-movflags", "+faststart",
        str(OUT_MP4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    def write_scene(render_fn, anim_s: float, hold_s: float) -> Image.Image:
        n_anim = int(anim_s * FPS)
        last = None
        for i in range(n_anim):
            last = render_fn(i / max(1, n_anim - 1))
            proc.stdin.write(last.tobytes())
        assert last is not None
        lb = last.tobytes()
        for _ in range(int(hold_s * FPS)):
            proc.stdin.write(lb)
        return last

    def crossfade(img_a: Image.Image, img_b: Image.Image, dur_s: float = 0.35) -> None:
        n = int(dur_s * FPS)
        for i in range(1, n + 1):
            a = i / (n + 1)
            blended = Image.blend(img_a, img_b, a)
            proc.stdin.write(blended.tobytes())

    f1 = write_scene(lambda t: scene_time_cost(t, icon), 0.9, 3.6)
    s2_0 = scene_gerber_table(0.05, icon)
    crossfade(f1, s2_0)
    f2 = write_scene(lambda t: scene_gerber_table(t, icon), 1.0, 4.0)
    s3_0 = scene_electrical(0.05, icon)
    crossfade(f2, s3_0)
    f3 = write_scene(lambda t: scene_electrical(t, icon), 0.9, 4.1)
    s4 = scene_board_summary(board_panel, icon)
    crossfade(f3, s4)
    s4b = s4.tobytes()
    for _ in range(int(4.0 * FPS)):
        proc.stdin.write(s4b)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with {rc}")
    print(f"Saved clean numbers video: {OUT_MP4}")


if __name__ == "__main__":
    main()
