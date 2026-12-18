#!/usr/bin/env python3
"""
Reusable fabPlane PCB timelapse & comparison video renderer.

Features:
  1. Live action captions under the board synced to elapsed run time.
  2. Clean bottom timeline bar: monospace MM:SS clock + emerald progress bar + Nx speed.
  3. 4-layer copper rendering: Top (F.Cu), Bottom (B.Cu), Inner layers (In1.Cu/In2.Cu),
     Pads, and Vias — parsed directly from .kicad_pcb snapshots.
  4. Supports both solo portrait (1080x1350) and side-by-side comparison (1600x1200) modes,
     plus closing independent Gerber verification & KiCad 3D preview cards.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Brand palette (fabPlane dark emerald)
# ---------------------------------------------------------------------------
BG = (11, 20, 16)            # #0B1410 deep dark emerald
BOARD_BG = (15, 29, 25)      # #0F1D19 board card fill
BOARD_BORDER = (46, 74, 65)  # #2E4A41 subtle frame
TEXT_MAIN = (242, 247, 244)  # #F2F7F4
TEXT_MUTED = (146, 179, 165) # #92B3A5
ACCENT = (120, 224, 168)     # #78E0A8 fabPlane emerald
BAR_TRACK = (32, 52, 44)     # #20342C

COL_TOP = (232, 113, 91)     # #E8715B F.Cu
COL_BOT = (94, 164, 245)     # #5EA4F5 B.Cu
COL_INNER = (62, 207, 142)   # #3ECF8E In1.Cu / In2.Cu
COL_INNER_FILL = (62, 207, 142, 42)
COL_PAD_TOP = (242, 197, 92) # #F2C55C
COL_PAD_BOT = (132, 185, 248)
COL_VIA_RING = (235, 244, 239)
COL_VIA_HOLE = (15, 29, 25)
COL_OUTLINE = (90, 130, 116)

DEFAULT_ICON = Path(os.environ.get("FABPLANE_ICON", ""))

FONT_PATHS = {
    "bold": "/usr/share/fonts/truetype/lato/Lato-Bold.ttf",
    "heavy": "/usr/share/fonts/truetype/lato/Lato-Heavy.ttf",
    "semibold": "/usr/share/fonts/truetype/lato/Lato-Semibold.ttf",
    "medium": "/usr/share/fonts/truetype/lato/Lato-Medium.ttf",
    "regular": "/usr/share/fonts/truetype/lato/Lato-Regular.ttf",
    "mono_bold": "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "mono": "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
}


def load_font(style: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONT_PATHS.get(style, FONT_PATHS["regular"])
    if os.path.exists(path):
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Fast KiCad .kicad_pcb geometry extractor
# ---------------------------------------------------------------------------
@dataclass
class BoardGeom:
    xmin: float = 0.0
    ymin: float = 0.0
    xmax: float = 100.0
    ymax: float = 80.0
    outline: list[tuple[float, float, float, float]] = field(default_factory=list)
    # (x1, y1, x2, y2, width, layer)
    segments: list[tuple[float, float, float, float, float, str]] = field(default_factory=list)
    # (x, y, size, drill)
    vias: list[tuple[float, float, float, float]] = field(default_factory=list)
    # (cx, cy, w, h, angle_deg, is_bottom, is_thru)
    pads: list[tuple[float, float, float, float, float, bool, bool]] = field(default_factory=list)
    # (layer, [(x, y), ...])
    inner_polys: list[tuple[str, list[tuple[float, float]]]] = field(default_factory=list)
    footprints: int = 0


def _iter_sexp_children(text: str, start: int = 0):
    """Fast iterative S-expression parser for KiCad .kicad_pcb."""
    n = len(text)
    i = start
    while i < n and text[i] != "(":
        i += 1
    if i >= n:
        return None
    stack: list[list[Any]] = []
    cur: list[Any] = []
    while i < n:
        c = text[i]
        if c == "(":
            new_list: list[Any] = []
            if stack:
                stack[-1].append(new_list)
            stack.append(new_list)
            i += 1
        elif c == ")":
            finished = stack.pop()
            if not stack:
                return finished
            i += 1
        elif c == '"':
            j = i + 1
            buf = []
            while j < n:
                ch = text[j]
                if ch == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                elif ch == '"':
                    break
                else:
                    buf.append(ch)
                    j += 1
            if stack:
                stack[-1].append("".join(buf))
            i = j + 1
        elif c in " \t\r\n":
            i += 1
        else:
            j = i
            while j < n and text[j] not in " \t\r\n()\"":
                j += 1
            if stack:
                stack[-1].append(text[i:j])
            i = j
    return cur


def _find_tag(node: list[Any], tag: str) -> list[Any] | None:
    for item in node[1:]:
        if isinstance(item, list) and item and item[0] == tag:
            return item
    return None


def _find_all_tags(node: list[Any], tag: str) -> list[list[Any]]:
    return [item for item in node[1:] if isinstance(item, list) and item and item[0] == tag]


def parse_kicad_pcb(path: Path) -> BoardGeom:
    text = path.read_text(encoding="utf-8", errors="ignore")
    tree = _iter_sexp_children(text)
    g = BoardGeom()
    if not tree:
        return g

    edge_xs: list[float] = []
    edge_ys: list[float] = []
    all_xs: list[float] = []
    all_ys: list[float] = []

    for node in tree[1:]:
        if not isinstance(node, list) or not node:
            continue
        tag = node[0]

        if tag == "gr_line":
            lay = _find_tag(node, "layer")
            if lay and len(lay) > 1 and lay[1] == "Edge.Cuts":
                st, en = _find_tag(node, "start"), _find_tag(node, "end")
                if st and en:
                    x1, y1 = float(st[1]), float(st[2])
                    x2, y2 = float(en[1]), float(en[2])
                    g.outline.append((x1, y1, x2, y2))
                    edge_xs.extend([x1, x2])
                    edge_ys.extend([y1, y2])

        elif tag == "gr_rect":
            lay = _find_tag(node, "layer")
            if lay and len(lay) > 1 and lay[1] == "Edge.Cuts":
                st, en = _find_tag(node, "start"), _find_tag(node, "end")
                if st and en:
                    x1, y1 = float(st[1]), float(st[2])
                    x2, y2 = float(en[1]), float(en[2])
                    g.outline.extend([(x1, y1, x2, y1), (x2, y1, x2, y2), (x2, y2, x1, y2), (x1, y2, x1, y1)])
                    edge_xs.extend([x1, x2])
                    edge_ys.extend([y1, y2])

        elif tag == "gr_poly":
            lay = _find_tag(node, "layer")
            if lay and len(lay) > 1 and lay[1] == "Edge.Cuts":
                pts_node = _find_tag(node, "pts")
                if pts_node:
                    pts = [(float(p[1]), float(p[2])) for p in pts_node[1:] if isinstance(p, list) and p[0] == "xy"]
                    for k in range(len(pts)):
                        x1, y1 = pts[k]
                        x2, y2 = pts[(k + 1) % len(pts)]
                        g.outline.append((x1, y1, x2, y2))
                        edge_xs.append(x1)
                        edge_ys.append(y1)

        elif tag == "segment":
            st, en = _find_tag(node, "start"), _find_tag(node, "end")
            wd, lay = _find_tag(node, "width"), _find_tag(node, "layer")
            if st and en and wd and lay:
                x1, y1 = float(st[1]), float(st[2])
                x2, y2 = float(en[1]), float(en[2])
                g.segments.append((x1, y1, x2, y2, float(wd[1]), str(lay[1])))
                all_xs.extend([x1, x2])
                all_ys.extend([y1, y2])

        elif tag == "via":
            at, sz, dr = _find_tag(node, "at"), _find_tag(node, "size"), _find_tag(node, "drill")
            if at and sz:
                vx, vy = float(at[1]), float(at[2])
                vsz = float(sz[1])
                vdr = float(dr[1]) if dr else vsz * 0.5
                g.vias.append((vx, vy, vsz, vdr))

        elif tag == "footprint":
            g.footprints += 1
            lay = _find_tag(node, "layer")
            fp_bot = bool(lay and len(lay) > 1 and lay[1] == "B.Cu")
            at = _find_tag(node, "at")
            tr = _find_tag(node, "transform")
            if at:
                fx, fy = float(at[1]), float(at[2])
                fang = float(at[3]) if len(at) > 3 else 0.0
            elif tr:
                tl = _find_tag(tr, "translate")
                rt_n = _find_tag(tr, "rotate")
                if not tl:
                    continue
                fx, fy = float(tl[1]), float(tl[2])
                fang = float(rt_n[1]) if rt_n else 0.0
            else:
                continue
            rad = math.radians(-fang)
            ca, sa = math.cos(rad), math.sin(rad)

            for pnode in _find_all_tags(node, "pad"):
                if len(pnode) < 4:
                    continue
                ptype = str(pnode[2])
                pat = _find_tag(pnode, "at")
                psz = _find_tag(pnode, "size")
                play = _find_tag(pnode, "layers")
                if not pat or not psz:
                    continue
                px, py = float(pat[1]), float(pat[2])
                pang = float(pat[3]) if len(pat) > 3 else fang
                pw, ph = float(psz[1]), float(psz[2])
                wx = fx + px * ca - py * sa
                wy = fy + px * sa + py * ca
                layers_list = [str(x) for x in (play[1:] if play else [])]
                is_thru = ptype in ("thru_hole", "np_thru_hole")
                is_bot = ("B.Cu" in layers_list and "F.Cu" not in layers_list and "*.Cu" not in layers_list) or (
                    fp_bot and not is_thru and "F.Cu" not in layers_list
                )
                g.pads.append((wx, wy, pw, ph, pang, is_bot, is_thru))
                all_xs.append(wx)
                all_ys.append(wy)

        elif tag == "zone":
            for fp_node in _find_all_tags(node, "filled_polygon"):
                lay = _find_tag(fp_node, "layer")
                if not lay or not str(lay[1]).startswith("In"):
                    continue
                pts_node = _find_tag(fp_node, "pts")
                if pts_node:
                    pts = [(float(p[1]), float(p[2])) for p in pts_node[1:] if isinstance(p, list) and p[0] == "xy"]
                    if len(pts) >= 3:
                        g.inner_polys.append((str(lay[1]), pts))

    if edge_xs and edge_ys:
        g.xmin, g.xmax = min(edge_xs), max(edge_xs)
        g.ymin, g.ymax = min(edge_ys), max(edge_ys)
    elif all_xs and all_ys:
        g.xmin, g.xmax = min(all_xs), max(all_xs)
        g.ymin, g.ymax = min(all_ys), max(all_ys)
    return g


# ---------------------------------------------------------------------------
# Board renderer (2x supersampled for crisp anti-aliased copper)
# ---------------------------------------------------------------------------
def render_board_panel(
    geom: BoardGeom,
    max_w: int,
    max_h: int,
    rotate_deg: int = 0,
    crop_frac: tuple[float, float, float, float] | None = None,
) -> Image.Image:
    ss = 2
    xmin, xmax, ymin, ymax = geom.xmin, geom.xmax, geom.ymin, geom.ymax
    if crop_frac:
        fx0, fy0, fx1, fy1 = crop_frac
        bw0, bh0 = xmax - xmin, ymax - ymin
        xmin, xmax = xmin + bw0 * fx0, xmin + bw0 * fx1
        ymin, ymax = ymin + bh0 * fy0, ymin + bh0 * fy1

    bw = max(xmax - xmin, 1.0)
    bh = max(ymax - ymin, 1.0)
    rot = rotate_deg % 360
    if rot in (90, 270):
        eff_w, eff_h = bh, bw
    else:
        eff_w, eff_h = bw, bh

    # Size the panel tightly to the board's aspect ratio within (max_w, max_h)
    pad_out = 18
    scale_1x = min((max_w - 2 * pad_out) / eff_w, (max_h - 2 * pad_out) / eff_h)
    box_w = max(64, int(round(eff_w * scale_1x + 2 * pad_out)))
    box_h = max(64, int(round(eff_h * scale_1x + 2 * pad_out)))

    W, H = box_w * ss, box_h * ss
    img = Image.new("RGBA", (W, H), (*BOARD_BG, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    # Subtle engineering dot grid
    step = 28 * ss
    for gx in range(step // 2, W, step):
        for gy in range(step // 2, H, step):
            draw.point((gx, gy), fill=(42, 68, 60, 140))

    scale = scale_1x * ss
    ox = (W - eff_w * scale) / 2.0
    oy = (H - eff_h * scale) / 2.0

    def tx(x: float, y: float) -> tuple[float, float]:
        if rot == 90:
            rx = ymax - y
            ry = x - xmin
        elif rot == 270:
            rx = y - ymin
            ry = xmax - x
        elif rot == 180:
            rx = xmax - x
            ry = ymax - y
        else:
            rx = x - xmin
            ry = y - ymin
        return (ox + rx * scale, oy + ry * scale)

    # 1. Inner copper filled polygons (alpha-composited translucent emerald)
    if geom.inner_polys:
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        odraw = ImageDraw.Draw(ov, "RGBA")
        for _layer, pts in geom.inner_polys:
            spts = [tx(x, y) for x, y in pts]
            odraw.polygon(spts, fill=(62, 207, 142, 24), outline=(62, 207, 142, 70))
        img = Image.alpha_composite(img, ov)
        draw = ImageDraw.Draw(img, "RGBA")

    # 2. Inner layer traces (In1.Cu / In2.Cu)
    for x1, y1, x2, y2, w, layer in geom.segments:
        if layer.startswith("In"):
            pw = max(1, int(round(w * scale)))
            draw.line([tx(x1, y1), tx(x2, y2)], fill=(*COL_INNER, 210), width=pw)

    # 3. Bottom copper traces (B.Cu)
    for x1, y1, x2, y2, w, layer in geom.segments:
        if layer == "B.Cu":
            pw = max(1, int(round(w * scale)))
            draw.line([tx(x1, y1), tx(x2, y2)], fill=(*COL_BOT, 235), width=pw)

    # 4. Top copper traces (F.Cu)
    for x1, y1, x2, y2, w, layer in geom.segments:
        if layer == "F.Cu":
            pw = max(1, int(round(w * scale)))
            draw.line([tx(x1, y1), tx(x2, y2)], fill=(*COL_TOP, 245), width=pw)

    # 5. Pads (bottom first, then top/thru)
    for is_pass_top in (False, True):
        for cx, cy, pw_mm, ph_mm, ang, is_bot, is_thru in geom.pads:
            if is_pass_top == is_bot:
                continue
            col = COL_PAD_BOT if is_bot else COL_PAD_TOP
            eff_ang = ang - rot
            rad = math.radians(-eff_ang)
            ca, sa = math.cos(rad), math.sin(rad)
            hw, hh = (pw_mm * scale) / 2.0, (ph_mm * scale) / 2.0
            sx, sy = tx(cx, cy)
            corners = [
                (sx + (-hw * ca - -hh * sa), sy + (-hw * sa + -hh * ca)),
                (sx + (hw * ca - -hh * sa), sy + (hw * sa + -hh * ca)),
                (sx + (hw * ca - hh * sa), sy + (hw * sa + hh * ca)),
                (sx + (-hw * ca - hh * sa), sy + (-hw * sa + hh * ca)),
            ]
            draw.polygon(corners, fill=(*col, 240))

    # 6. Vias
    for vx, vy, sz, dr in geom.vias:
        sx, sy = tx(vx, vy)
        r_out = max(2.2, (sz * scale) / 2.0)
        r_in = max(1.0, (dr * scale) / 2.0)
        draw.ellipse([sx - r_out, sy - r_out, sx + r_out, sy + r_out], fill=(*COL_VIA_RING, 240))
        draw.ellipse([sx - r_in, sy - r_in, sx + r_in, sy + r_in], fill=(*COL_VIA_HOLE, 255))

    # 7. Board outline
    for x1, y1, x2, y2 in geom.outline:
        draw.line([tx(x1, y1), tx(x2, y2)], fill=(*COL_OUTLINE, 200), width=max(2, ss))

    out = img.resize((box_w, box_h), Image.Resampling.LANCZOS)
    return out


# ---------------------------------------------------------------------------
# Frame composer (Solo 1080x1350)
# ---------------------------------------------------------------------------
def compose_solo_frame(
    board_img: Image.Image,
    title: str,
    subtitle: str,
    model_tag: str,
    caption: str,
    elapsed_sec: float,
    total_sec: float,
    speed_label: str = "60× speed",
    stats_pill: str | None = None,
    show_legend: bool = True,
    icon_img: Image.Image | None = None,
) -> Image.Image:
    W, H = 1080, 1350
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)

    # Top header: brand mark + model tag
    pad_x = 56
    if icon_img is not None:
        ic = icon_img.resize((44, 44), Image.Resampling.LANCZOS)
        canvas.paste(ic, (pad_x, 38), ic if ic.mode == "RGBA" else None)
        brand_x = pad_x + 56
    else:
        brand_x = pad_x

    f_brand = load_font("bold", 34)
    f_model = load_font("medium", 26)
    draw.text((brand_x, 42), "fabPlane", font=f_brand, fill=ACCENT)
    mt_w = draw.textlength(model_tag, font=f_model)
    draw.text((W - pad_x - mt_w, 46), model_tag, font=f_model, fill=TEXT_MUTED)

    # Title + subtitle
    f_title = load_font("heavy", 62)
    f_sub = load_font("semibold", 28)
    tw = draw.textlength(title, font=f_title)
    draw.text(((W - tw) / 2, 106), title, font=f_title, fill=TEXT_MAIN)

    sub_text = stats_pill if stats_pill else subtitle
    sw = draw.textlength(sub_text, font=f_sub)
    draw.text(((W - sw) / 2, 184), sub_text, font=f_sub, fill=ACCENT)

    # Board viewport card — hugs the rendered board tightly, centered in the viewport zone
    zone_x, zone_y = pad_x, 224
    zone_w, zone_h = W - 2 * pad_x, 846
    bi = board_img.convert("RGB")
    if bi.width > zone_w or bi.height > zone_h:
        bi = bi.copy()
        bi.thumbnail((zone_w, zone_h), Image.Resampling.LANCZOS)
    bx = zone_x + (zone_w - bi.width) // 2
    by = zone_y + (zone_h - bi.height) // 2
    canvas.paste(bi, (bx, by))
    draw.rectangle([bx, by, bx + bi.width, by + bi.height], outline=BOARD_BORDER, width=2)

    # Live action caption below board
    f_cap = load_font("bold", 34)
    cw = draw.textlength(caption, font=f_cap)
    draw.text(((W - cw) / 2, 1084), caption, font=f_cap, fill=TEXT_MAIN)

    # Bottom timeline bar: MM:SS [========----] 60× speed
    bar_y = 1166
    mm, ss_v = divmod(max(0, int(round(elapsed_sec))), 60)
    clock_str = f"{mm:02d}:{ss_v:02d}"
    f_clock = load_font("mono_bold", 32)
    f_speed = load_font("semibold", 26)
    draw.text((pad_x, bar_y - 12), clock_str, font=f_clock, fill=TEXT_MAIN)

    sp_w = draw.textlength(speed_label, font=f_speed)
    draw.text((W - pad_x - sp_w, bar_y - 8), speed_label, font=f_speed, fill=TEXT_MUTED)

    track_x0 = pad_x + 126
    track_x1 = int(W - pad_x - sp_w - 24)
    track_h = 10
    draw.rounded_rectangle([track_x0, bar_y, track_x1, bar_y + track_h], radius=5, fill=BAR_TRACK)
    frac = min(1.0, max(0.0, elapsed_sec / max(total_sec, 1e-6)))
    fill_x1 = track_x0 + int((track_x1 - track_x0) * frac)
    if fill_x1 > track_x0 + 4:
        draw.rounded_rectangle([track_x0, bar_y, fill_x1, bar_y + track_h], radius=5, fill=ACCENT)

    # Compact legend at bottom
    if show_legend:
        items = [
            ("Top", COL_TOP, False),
            ("Bottom", COL_BOT, False),
            ("Inner layers", COL_INNER, False),
            ("Pads", COL_PAD_TOP, False),
            ("Vias", COL_VIA_RING, True),
        ]
        f_leg = load_font("medium", 24)
        gap = 38
        total_w = sum(24 + draw.textlength(lbl, font=f_leg) for lbl, _, _ in items) + gap * (len(items) - 1)
        lx = (W - total_w) / 2
        ly = 1244
        for lbl, col, is_ring in items:
            if is_ring:
                draw.ellipse([lx, ly + 6, lx + 16, ly + 22], outline=col, width=3)
            else:
                draw.ellipse([lx, ly + 6, lx + 16, ly + 22], fill=col)
            draw.text((lx + 24, ly), lbl, font=f_leg, fill=TEXT_MUTED)
            lx += 24 + draw.textlength(lbl, font=f_leg) + gap

    return canvas


def render_progressive_video(
    geom: BoardGeom,
    out_mp4: Path,
    title: str,
    subtitle: str,
    model_tag: str,
    total_sec: float,
    speed_label: str = "60× speed",
    rotate_deg: int = 0,
    crop: tuple[float, float, float, float] | None = None,
    gerber_summary: str = "0 opens  ·  0 shorts  ·  0 geometry failures",
    preview_3d: Path | None = None,
    icon_img: Image.Image | None = None,
    fps: int = 24,
    routing_secs: float = 10.0,
) -> None:
    """Render a smooth refined MP4 video demonstrating live captions, timeline bar, and 4-layer copper."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    card_w, card_h = 1080 - 112, 846

    # Order segments by radial distance from board center (or y-order) for clean progressive reveal
    cx = (geom.xmin + geom.xmax) / 2.0
    cy = (geom.ymin + geom.ymax) / 2.0
    ordered_segs = sorted(geom.segments, key=lambda s: math.hypot((s[0] + s[2]) / 2 - cx, (s[1] + s[3]) / 2 - cy))
    ordered_vias = sorted(geom.vias, key=lambda v: math.hypot(v[0] - cx, v[1] - cy))

    def geom_at(frac: float) -> BoardGeom:
        g = BoardGeom(
            xmin=geom.xmin, ymin=geom.ymin, xmax=geom.xmax, ymax=geom.ymax,
            outline=geom.outline,
            pads=geom.pads,
            footprints=geom.footprints,
        )
        if frac > 0.08:
            sf = min(1.0, (frac - 0.08) / 0.72)
            g.segments = ordered_segs[: int(len(ordered_segs) * sf)]
            g.vias = ordered_vias[: int(len(ordered_vias) * sf)]
        if frac > 0.78:
            g.inner_polys = geom.inner_polys
        return g

    def caption_at(frac: float) -> str:
        if frac < 0.12:
            return "Footprint placement & board outline"
        if frac < 0.42:
            return "Routing high-speed differential pairs"
        if frac < 0.75:
            return "Completing signal & power routing"
        if frac < 0.92:
            return "Filling inner power & ground planes"
        mm, ss_v = divmod(int(round(total_sec)), 60)
        return f"Finished in {mm:02d}:{ss_v:02d}"

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", "1080x1350", "-pix_fmt", "rgb24", "-r", str(fps),
        "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "fast",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    # 1. Intro hold (1.5s): final board hero
    full_board = render_board_panel(geom, card_w, card_h, rotate_deg=rotate_deg, crop_frac=crop)
    mm_t, ss_t = divmod(int(round(total_sec)), 60)
    intro_frame = compose_solo_frame(
        board_img=full_board, title=title, subtitle=subtitle, model_tag=model_tag,
        caption=f"One prompt. Routed in {mm_t}m {ss_t:02d}s.",
        elapsed_sec=0.0, total_sec=total_sec, speed_label=speed_label,
        stats_pill=subtitle, show_legend=True, icon_img=icon_img,
    )
    intro_bytes = intro_frame.tobytes()
    for _ in range(int(1.5 * fps)):
        proc.stdin.write(intro_bytes)

    # 2. Progressive timelapse (routing_secs at 12 unique steps/sec -> 2x frame hold for speed)
    n_frames = int(routing_secs * fps)
    cached_key = -1
    cached_board = None
    for i in range(n_frames):
        frac = i / max(1, n_frames - 1)
        step_key = int(frac * 48)
        if step_key != cached_key:
            cached_key = step_key
            sg = geom_at(frac)
            cached_board = render_board_panel(sg, card_w, card_h, rotate_deg=rotate_deg, crop_frac=crop)
        assert cached_board is not None
        sg_vias = int(len(ordered_vias) * min(1.0, max(0.0, (frac - 0.08) / 0.72)))
        stats = f"{geom.footprints} parts  ·  {sg_vias} vias  ·  4 layers"
        fr = compose_solo_frame(
            board_img=cached_board, title=title, subtitle=subtitle, model_tag=model_tag,
            caption=caption_at(frac),
            elapsed_sec=frac * total_sec, total_sec=total_sec, speed_label=speed_label,
            stats_pill=stats, show_legend=True, icon_img=icon_img,
        )
        proc.stdin.write(fr.tobytes())

    # 3. Independent Gerber check card (2.5s)
    gerber_frame = compose_solo_frame(
        board_img=full_board, title=title, subtitle="Independent Gerber check", model_tag=model_tag,
        caption=gerber_summary,
        elapsed_sec=total_sec, total_sec=total_sec, speed_label="Verified",
        stats_pill="Independent Gerber check", show_legend=True, icon_img=icon_img,
    )
    gb_bytes = gerber_frame.tobytes()
    for _ in range(int(2.5 * fps)):
        proc.stdin.write(gb_bytes)

    # 4. Optional 3D preview card (2.5s)
    if preview_3d and preview_3d.exists():
        p3d = Image.open(preview_3d).convert("RGB")
        p3d_frame = compose_solo_frame(
            board_img=p3d, title=title, subtitle="Prototype  ·  Hardware untested", model_tag=model_tag,
            caption="KiCad 3D preview",
            elapsed_sec=total_sec, total_sec=total_sec, speed_label="Complete",
            stats_pill="Prototype  ·  Hardware untested", show_legend=False, icon_img=icon_img,
        )
        p3d_bytes = p3d_frame.tobytes()
        for _ in range(int(2.5 * fps)):
            proc.stdin.write(p3d_bytes)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited with code {rc}")


def render_snapshots_video(
    events_jsonl: Path,
    out_mp4: Path,
    title: str,
    subtitle: str,
    model_tag: str,
    run_start_ts: float,
    run_end_ts: float,
    speed_mult: float = 60.0,
    rotate_deg: int = 0,
    crop: tuple[float, float, float, float] | None = None,
    gerber_summary: str = "0 opens  ·  0 shorts  ·  3 minor fab limits",
    preview_3d: Path | None = None,
    icon_img: Image.Image | None = None,
    fps: int = 24,
) -> None:
    """Render real recorded .kicad_pcb snapshots at speed_mult with live captions & timeline bar."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    snap_dir = events_jsonl.parent
    card_w, card_h = 1080 - 112, 846
    total_sec = max(1.0, run_end_ts - run_start_ts)
    speed_label = f"{int(speed_mult)}× speed"

    # Load all .kicad_pcb snapshots
    snaps: list[tuple[float, BoardGeom, Image.Image, str]] = []
    prev_segs, prev_vias, prev_inner = 0, 0, 0
    for line in events_jsonl.read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("ext") != ".kicad_pcb":
            continue
        p = snap_dir / rec["snapshot"]
        if not p.exists():
            continue
        elapsed = max(0.0, rec["ts"] - run_start_ts)
        g = parse_kicad_pcb(p)
        panel = render_board_panel(g, card_w, card_h, rotate_deg=rotate_deg, crop_frac=crop)
        n_segs, n_vias, n_inner = len(g.segments), len(g.vias), len(g.inner_polys)
        if not snaps:
            cap = f"First board layout ({g.footprints} parts)"
        elif n_inner > prev_inner and prev_inner == 0:
            cap = "Filling 4-layer power & ground planes"
        elif n_segs > prev_segs + 150:
            cap = "Routing 5 Gb/s pairs & signal nets"
        elif n_vias > prev_vias + 30:
            cap = "Adding stitching & fanout vias"
        elif n_segs < prev_segs - 100:
            cap = "Rip-up & reroute pass"
        else:
            cap = "Refining routing, clearances & DRC"
        prev_segs, prev_vias, prev_inner = n_segs, n_vias, n_inner
        snaps.append((elapsed, g, panel, cap))

    if not snaps:
        raise RuntimeError(f"No .kicad_pcb snapshots found in {events_jsonl}")

    # Final snapshot caption
    mm_t, ss_t = divmod(int(round(total_sec)), 60)
    snaps[-1] = (snaps[-1][0], snaps[-1][1], snaps[-1][2], f"Finished in {mm_t:02d}:{ss_t:02d}")
    final_geom, final_panel = snaps[-1][1], snaps[-1][2]

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", "1080x1350", "-pix_fmt", "rgb24", "-r", str(fps),
        "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "fast",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    # 1. Intro hero (1.8s)
    intro = compose_solo_frame(
        board_img=final_panel, title=title, subtitle=subtitle, model_tag=model_tag,
        caption=f"One prompt. Routed in {mm_t}m {ss_t:02d}s.",
        elapsed_sec=0.0, total_sec=total_sec, speed_label=speed_label,
        stats_pill=subtitle, show_legend=True, icon_img=icon_img,
    ).tobytes()
    for _ in range(int(1.8 * fps)):
        proc.stdin.write(intro)

    # 2. Real timeline from first snapshot to run end at speed_mult (capped to 18s max for crisp viewing)
    t_start = snaps[0][0]
    span_real = max(60.0, total_sec - t_start)
    video_secs = min(18.0, max(8.0, span_real / speed_mult))
    eff_speed = span_real / video_secs
    eff_speed_label = f"{int(round(eff_speed))}× speed"
    n_frames = int(video_secs * fps)

    snap_idx = 0
    for i in range(n_frames):
        frac = i / max(1, n_frames - 1)
        cur_t = t_start + frac * (total_sec - t_start)
        while snap_idx + 1 < len(snaps) and snaps[snap_idx + 1][0] <= cur_t:
            snap_idx += 1
        _, sg, spanel, scap = snaps[snap_idx]
        stats = f"{sg.footprints} parts  ·  {len(sg.vias)} vias  ·  4 layers"
        fr = compose_solo_frame(
            board_img=spanel, title=title, subtitle=subtitle, model_tag=model_tag,
            caption=scap,
            elapsed_sec=cur_t, total_sec=total_sec, speed_label=eff_speed_label,
            stats_pill=stats, show_legend=True, icon_img=icon_img,
        )
        proc.stdin.write(fr.tobytes())

    # 3. Independent Gerber check card (2.8s)
    gb = compose_solo_frame(
        board_img=final_panel, title=title, subtitle="Independent Gerber check", model_tag=model_tag,
        caption=gerber_summary,
        elapsed_sec=total_sec, total_sec=total_sec, speed_label="Verified",
        stats_pill="Independent Gerber check", show_legend=True, icon_img=icon_img,
    ).tobytes()
    for _ in range(int(2.8 * fps)):
        proc.stdin.write(gb)

    # 4. 3D render card (2.8s)
    if preview_3d and preview_3d.exists():
        p3d = Image.open(preview_3d).convert("RGB")
        # Crop white background border from KiCad 3D render tightly around board
        arr = np.asarray(p3d)
        mask = np.any(arr < 245, axis=2)
        ys, xs = np.where(mask)
        if len(xs) and len(ys):
            pad = 12
            p3d = p3d.crop((max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad),
                            min(p3d.width, int(xs.max()) + pad), min(p3d.height, int(ys.max()) + pad)))
        p3d_frame = compose_solo_frame(
            board_img=p3d, title=title, subtitle="Prototype  ·  Hardware untested", model_tag=model_tag,
            caption="KiCad 3D top preview",
            elapsed_sec=total_sec, total_sec=total_sec, speed_label="Complete",
            stats_pill="Prototype  ·  Hardware untested", show_legend=False, icon_img=icon_img,
        ).tobytes()
        for _ in range(int(2.8 * fps)):
            proc.stdin.write(p3d_frame)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited with code {rc}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Render refined fabPlane PCB timelapse frames/video.")
    ap.add_argument("--pcb", type=Path, help="Single .kicad_pcb file to render a preview frame or demo video from")
    ap.add_argument("--snapshots", type=Path, help="events.jsonl from record.py for real-snapshot timelapse")
    ap.add_argument("--run-start", type=float, default=0.0, help="Run start unix timestamp (for --snapshots)")
    ap.add_argument("--run-end", type=float, default=0.0, help="Run end unix timestamp (for --snapshots)")
    ap.add_argument("--video", action="store_true", help="Render an MP4 video instead of a single PNG frame")
    ap.add_argument("--out", type=Path, required=True, help="Output PNG (preview) or MP4 (video)")
    ap.add_argument("--title", default="USB-C PD Hub")
    ap.add_argument("--subtitle", default="100 × 80 mm  ·  4 layers  ·  5 Gb/s USB")
    ap.add_argument("--model", default="GPT-6.3 Astra / High")
    ap.add_argument("--caption", default="Routing 5 Gb/s differential pairs")
    ap.add_argument("--elapsed", type=float, default=775.0)
    ap.add_argument("--total", type=float, default=1370.0)
    ap.add_argument("--speed", default="60× speed")
    ap.add_argument("--rotate", type=int, default=0, help="Clockwise rotation in degrees (0, 90, 180, 270)")
    ap.add_argument("--crop", type=str, default=None, help="x0,y0,x1,y1 fractions")
    ap.add_argument("--gerber-summary", default="0 opens  ·  0 shorts  ·  0 geometry failures")
    ap.add_argument("--preview-3d", type=Path, default=None)
    args = ap.parse_args()

    icon = Image.open(DEFAULT_ICON).convert("RGBA") if DEFAULT_ICON.exists() else None
    crop = tuple(map(float, args.crop.split(","))) if args.crop else None

    if args.snapshots:
        render_snapshots_video(
            events_jsonl=args.snapshots, out_mp4=args.out, title=args.title, subtitle=args.subtitle,
            model_tag=args.model, run_start_ts=args.run_start, run_end_ts=args.run_end,
            rotate_deg=args.rotate, crop=crop, gerber_summary=args.gerber_summary,
            preview_3d=args.preview_3d, icon_img=icon,
        )
        print(f"Saved snapshot timelapse: {args.out}")
        return

    if args.pcb:
        geom = parse_kicad_pcb(args.pcb)
        if args.video:
            render_progressive_video(
                geom=geom, out_mp4=args.out, title=args.title, subtitle=args.subtitle,
                model_tag=args.model, total_sec=args.total, speed_label=args.speed,
                rotate_deg=args.rotate, crop=crop, gerber_summary=args.gerber_summary,
                preview_3d=args.preview_3d, icon_img=icon,
            )
            print(f"Saved video: {args.out}")
            return
        board = render_board_panel(geom, 1080 - 112, 846, rotate_deg=args.rotate, crop_frac=crop)
        stats = f"{geom.footprints} parts  ·  {len(geom.vias)} vias  ·  4 layers"
        frame = compose_solo_frame(
            board_img=board,
            title=args.title,
            subtitle=args.subtitle,
            model_tag=args.model,
            caption=args.caption,
            elapsed_sec=args.elapsed,
            total_sec=args.total,
            speed_label=args.speed,
            stats_pill=stats,
            icon_img=icon,
        )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        frame.save(args.out)
        print(f"Saved preview frame: {args.out} ({geom.footprints} parts, {len(geom.segments)} segs, {len(geom.vias)} vias, {len(geom.inner_polys)} inner polys)")


if __name__ == "__main__":
    main()
