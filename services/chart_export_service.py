"""Export Progress & Knowledge Map charts as crisp PNG or JPG images using Pillow.

Works 100% deterministically on macOS, Linux, and Streamlit Cloud without requiring
Kaleido/Chromium, and supports both English (LTR) and Urdu (RTL via bundled fonts).
"""

from __future__ import annotations

import io
import math
from datetime import datetime, timezone
from typing import Any

from PIL import Image, ImageDraw

from services.chat_export_service import _has_urdu_or_arabic, _load_font, _shape_rtl

STATUS_COLORS = {
    "mastered": "#52A475",
    "developing": "#D99B52",
    "needs_revision": "#D46A6A",
    "current": "#5B8EC9",
    "not_started": "#A3B1B8",
}

STATUS_LABELS_EN = {
    "mastered": "Mastered",
    "developing": "Developing",
    "needs_revision": "Needs Revision",
    "current": "Current / In Plan",
    "not_started": "Not Started",
}

STATUS_LABELS_UR = {
    "mastered": "مہارت حاصل",
    "developing": "بہتری کی طرف",
    "needs_revision": "دہرائی کی ضرورت",
    "current": "جاری",
    "not_started": "شروع نہیں کیا",
}


def _fmt_text(text: str) -> str:
    return _shape_rtl(text) if _has_urdu_or_arabic(text) else text


def _draw_header(img: Image.Image, draw: ImageDraw.ImageDraw, title: str, subtitle: str) -> int:
    w = img.width
    draw.rectangle([0, 0, w, 78], fill="#3A6F70")
    t_urdu = _has_urdu_or_arabic(title)
    f_title = _load_font(22, urdu=t_urdu)
    f_sub = _load_font(13, urdu=False)
    draw.text((32, 14), _fmt_text(title[:76]), fill="#FFFFFF", font=f_title)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    draw.text((32, 48), f"{subtitle}  |  Exported {ts}", fill="#E2F1F0", font=f_sub)
    return 96


def _to_bytes(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    fmt_u = fmt.upper()
    if fmt_u in ("JPG", "JPEG"):
        img.convert("RGB").save(buf, format="JPEG", quality=94, optimize=True)
    else:
        img.save(buf, format="PNG")
    return buf.getvalue()


def _render_horizontal_bar(
    items: list[tuple[str, float, str]],
    title: str,
    subtitle: str,
    lang: str = "en",
) -> Image.Image:
    n = max(1, len(items))
    w = 1040
    row_h = 44
    h = max(360, 140 + n * row_h + 40)
    img = Image.new("RGB", (w, h), "#F7F9F7")
    draw = ImageDraw.Draw(img)
    y0 = _draw_header(img, draw, title, subtitle)

    # Card background
    draw.rounded_rectangle([24, y0, w - 24, h - 24], radius=14, fill="#FFFFFF", outline="#DCE5E1", width=2)

    label_x = 42
    bar_x0 = 330
    bar_x1 = w - 100
    bar_max_w = max(120, bar_x1 - bar_x0)

    f_lbl_en = _load_font(14, urdu=False)
    f_lbl_ur = _load_font(16, urdu=True)
    f_val = _load_font(13, urdu=False)

    # Vertical grid lines (0%, 25%, 50%, 75%, 100%)
    for pct in (0, 25, 50, 75, 100):
        gx = int(bar_x0 + (pct / 100.0) * bar_max_w)
        draw.line([(gx, y0 + 20), (gx, h - 54)], fill="#E8EFED", width=1)
        draw.text((gx - 12, h - 48), f"{pct}%", fill="#6B7C82", font=f_val)

    cy = y0 + 28
    for lbl, val, color in items:
        short_lbl = lbl if len(lbl) <= 32 else lbl[:31] + "…"
        is_ur = _has_urdu_or_arabic(short_lbl)
        f_lbl = f_lbl_ur if is_ur else f_lbl_en
        draw.text((label_x, cy + 4), _fmt_text(short_lbl), fill="#24343B", font=f_lbl)

        # Background track
        draw.rounded_rectangle([bar_x0, cy + 4, bar_x1, cy + 28], radius=6, fill="#EDF2F1")
        fill_w = max(4, int((max(0.0, min(100.0, val)) / 100.0) * bar_max_w))
        if val > 0:
            draw.rounded_rectangle([bar_x0, cy + 4, bar_x0 + fill_w, cy + 28], radius=6, fill=color)
        draw.text((bar_x1 + 12, cy + 8), f"{val:.0f}%", fill="#24343B", font=f_val)
        cy += row_h

    return img


def _render_vertical_bar(
    items: list[tuple[str, float, str]],
    title: str,
    subtitle: str,
) -> Image.Image:
    display_items = items[:12]
    w = 1040
    h = 540
    img = Image.new("RGB", (w, h), "#F7F9F7")
    draw = ImageDraw.Draw(img)
    y0 = _draw_header(img, draw, title, subtitle)
    draw.rounded_rectangle([24, y0, w - 24, h - 24], radius=14, fill="#FFFFFF", outline="#DCE5E1", width=2)

    chart_x0, chart_x1 = 84, w - 48
    chart_y0, chart_y1 = y0 + 36, h - 108
    chart_h = chart_y1 - chart_y0
    f_sm = _load_font(12, urdu=False)

    for pct in (0, 25, 50, 75, 100):
        gy = int(chart_y1 - (pct / 100.0) * chart_h)
        draw.line([(chart_x0, gy), (chart_x1, gy)], fill="#E8EFED", width=1)
        draw.text((38, gy - 7), f"{pct}%", fill="#6B7C82", font=f_sm)

    n = max(1, len(display_items))
    slot_w = (chart_x1 - chart_x0) / n
    bar_w = max(18, min(56, int(slot_w * 0.56)))

    for idx, (lbl, val, color) in enumerate(display_items):
        cx = int(chart_x0 + (idx + 0.5) * slot_w)
        bh = int((max(0.0, min(100.0, val)) / 100.0) * chart_h)
        if bh > 0:
            draw.rounded_rectangle([cx - bar_w // 2, chart_y1 - bh, cx + bar_w // 2, chart_y1], radius=6, fill=color)
        draw.text((cx - 14, max(chart_y0 - 18, chart_y1 - bh - 20)), f"{val:.0f}%", fill="#24343B", font=f_sm)
        short = lbl if len(lbl) <= 13 else lbl[:12] + "…"
        f_l = _load_font(12, urdu=_has_urdu_or_arabic(short))
        txt = _fmt_text(short)
        tw = f_l.getlength(txt)
        draw.text((cx - tw / 2, chart_y1 + 10 + (18 if idx % 2 else 0)), txt, fill="#24343B", font=f_l)

    return img


def _render_radar_chart(
    items: list[tuple[str, float, str]],
    title: str,
    subtitle: str,
) -> Image.Image:
    display_items = items[:10]
    w, h = 960, 620
    img = Image.new("RGB", (w, h), "#F7F9F7")
    draw = ImageDraw.Draw(img)
    y0 = _draw_header(img, draw, title, subtitle)
    draw.rounded_rectangle([24, y0, w - 24, h - 24], radius=14, fill="#FFFFFF", outline="#DCE5E1", width=2)

    cx, cy = w // 2, (y0 + h - 24) // 2 + 6
    radius = 185
    n = max(3, len(display_items))
    f_sm = _load_font(12, urdu=False)

    # Concentric rings
    for pct in (25, 50, 75, 100):
        r = int(radius * pct / 100.0)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline="#DCE5E1", width=1)
        draw.text((cx + 4, cy - r - 14), f"{pct}%", fill="#6B7C82", font=f_sm)

    poly_pts: list[tuple[float, float]] = []
    for i, (lbl, val, color) in enumerate(display_items):
        angle = -math.pi / 2 + (2 * math.pi * i / len(display_items))
        ax = cx + radius * math.cos(angle)
        ay = cy + radius * math.sin(angle)
        draw.line([(cx, cy), (ax, ay)], fill="#E2EBE8", width=1)

        vr = radius * (max(0.0, min(100.0, val)) / 100.0)
        px = cx + vr * math.cos(angle)
        py = cy + vr * math.sin(angle)
        poly_pts.append((px, py))

        # Label outside ring
        short = lbl if len(lbl) <= 18 else lbl[:17] + "…"
        f_l = _load_font(13, urdu=_has_urdu_or_arabic(short))
        txt = _fmt_text(f"{short} ({val:.0f}%)")
        tw = f_l.getlength(txt)
        lx = cx + (radius + 26) * math.cos(angle) - (tw / 2 if abs(math.cos(angle)) < 0.3 else (tw if math.cos(angle) < 0 else 0))
        ly = cy + (radius + 22) * math.sin(angle) - 8
        draw.text((max(36, min(w - 36 - tw, lx)), ly), txt, fill="#24343B", font=f_l)

    if len(poly_pts) >= 3:
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        odraw.polygon(poly_pts, fill=(79, 138, 139, 75), outline=(58, 111, 112, 235))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        draw = ImageDraw.Draw(img)
        draw.line(poly_pts + [poly_pts[0]], fill="#3A6F70", width=3)

    for (px, py), (_, _, color) in zip(poly_pts, display_items):
        draw.ellipse([px - 6, py - 6, px + 6, py + 6], fill=color, outline="#FFFFFF", width=2)

    return img


def _render_donut_chart(
    status_counts: dict[str, int],
    title: str,
    subtitle: str,
    lang: str = "en",
) -> Image.Image:
    w, h = 920, 520
    img = Image.new("RGB", (w, h), "#F7F9F7")
    draw = ImageDraw.Draw(img)
    y0 = _draw_header(img, draw, title, subtitle)
    draw.rounded_rectangle([24, y0, w - 24, h - 24], radius=14, fill="#FFFFFF", outline="#DCE5E1", width=2)

    total = sum(status_counts.values()) or 1
    cx, cy = 310, (y0 + h - 24) // 2
    r_out, r_in = 148, 80
    labels_map = STATUS_LABELS_UR if lang == "ur" else STATUS_LABELS_EN

    start_deg = -90.0
    legend_y = y0 + 80
    f_leg = _load_font(15, urdu=(lang == "ur"))
    f_center = _load_font(22, urdu=False)
    f_sub = _load_font(13, urdu=False)

    for st_key in ("mastered", "developing", "current", "needs_revision", "not_started"):
        cnt = status_counts.get(st_key, 0)
        if cnt <= 0:
            continue
        sweep = 360.0 * (cnt / total)
        color = STATUS_COLORS.get(st_key, "#A3B1B8")
        draw.pieslice([cx - r_out, cy - r_out, cx + r_out, cy + r_out], start=start_deg, end=start_deg + sweep, fill=color, outline="#FFFFFF", width=2)
        start_deg += sweep

        # Legend row
        lx = 540
        draw.rounded_rectangle([lx, legend_y, lx + 20, legend_y + 20], radius=5, fill=color)
        pct = (cnt / total) * 100.0
        lbl_txt = f"{labels_map.get(st_key, st_key)}: {cnt} ({pct:.0f}%)"
        draw.text((lx + 30, legend_y + 1), _fmt_text(lbl_txt), fill="#24343B", font=f_leg)
        legend_y += 38

    draw.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], fill="#FFFFFF")
    tot_str = str(sum(status_counts.values()))
    tw = f_center.getlength(tot_str)
    draw.text((cx - tw / 2, cy - 18), tot_str, fill="#1F3A3D", font=f_center)
    sub_str = "Topics" if lang == "en" else "موضوعات"
    sw = f_sub.getlength(_fmt_text(sub_str))
    draw.text((cx - sw / 2, cy + 12), _fmt_text(sub_str), fill="#5A6B72", font=_load_font(13, urdu=(lang == "ur")))
    return img


def _render_line_trend(
    points: list[tuple[str, float, str]],
    title: str,
    subtitle: str,
) -> Image.Image:
    w, h = 1040, 500
    img = Image.new("RGB", (w, h), "#F7F9F7")
    draw = ImageDraw.Draw(img)
    y0 = _draw_header(img, draw, title, subtitle)
    draw.rounded_rectangle([24, y0, w - 24, h - 24], radius=14, fill="#FFFFFF", outline="#DCE5E1", width=2)

    chart_x0, chart_x1 = 84, w - 54
    chart_y0, chart_y1 = y0 + 38, h - 88
    chart_h = chart_y1 - chart_y0
    f_sm = _load_font(12, urdu=False)

    for pct in (0, 25, 50, 75, 100):
        gy = int(chart_y1 - (pct / 100.0) * chart_h)
        draw.line([(chart_x0, gy), (chart_x1, gy)], fill="#E8EFED", width=1)
        draw.text((38, gy - 7), f"{pct}%", fill="#6B7C82", font=f_sm)

    n = len(points)
    if n == 0:
        return img

    coords: list[tuple[int, int, str, float, str]] = []
    for i, (lbl, val, color) in enumerate(points):
        px = int(chart_x0 + (i / max(1, n - 1)) * (chart_x1 - chart_x0)) if n > 1 else (chart_x0 + chart_x1) // 2
        py = int(chart_y1 - (max(0.0, min(100.0, val)) / 100.0) * chart_h)
        coords.append((px, py, lbl, val, color))

    # Soft area fill under line
    if len(coords) >= 2:
        area_pts = [(coords[0][0], chart_y1)] + [(c[0], c[1]) for c in coords] + [(coords[-1][0], chart_y1)]
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(overlay).polygon(area_pts, fill=(79, 138, 139, 45))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        draw = ImageDraw.Draw(img)
        draw.line([(c[0], c[1]) for c in coords], fill="#3A6F70", width=3)

    step_lbl = max(1, n // 8)
    for idx, (px, py, lbl, val, color) in enumerate(coords):
        draw.ellipse([px - 7, py - 7, px + 7, py + 7], fill=color, outline="#FFFFFF", width=2)
        draw.text((px - 14, max(chart_y0 - 18, py - 24)), f"{val:.0f}%", fill="#24343B", font=f_sm)
        if idx % step_lbl == 0 or idx == n - 1:
            short = lbl if len(lbl) <= 12 else lbl[:11] + "…"
            tw = f_sm.getlength(short)
            draw.text((max(chart_x0, min(chart_x1 - tw, px - tw / 2)), chart_y1 + 12), short, fill="#5A6B72", font=f_sm)

    return img


def export_knowledge_map_image(
    map_data: dict[str, Any],
    chart_type: str = "map",
    lang: str = "en",
    fmt: str = "PNG",
    subject_name: str = "Knowledge & Skills Map",
) -> bytes:
    """Export Knowledge & Skills Map in the selected chart style as PNG or JPG."""
    nodes = map_data.get("nodes", [])
    title = f"Knowledge & Skills Progress — {subject_name}"
    items = [
        (
            n.get("title_ur") if lang == "ur" else n.get("title_en", n["id"]),
            float(n.get("mastery_score", 0.0)),
            STATUS_COLORS.get(n.get("status", "not_started"), "#A3B1B8"),
        )
        for n in nodes
    ]
    status_counts: dict[str, int] = {}
    for n in nodes:
        st = n.get("status", "not_started")
        status_counts[st] = status_counts.get(st, 0) + 1

    if chart_type == "donut":
        img = _render_donut_chart(status_counts, title, "Status Breakdown", lang=lang)
    elif chart_type == "radar":
        img = _render_radar_chart(items, title, "Topic Mastery Radar")
    elif chart_type == "column":
        img = _render_vertical_bar(items, title, "Topic Mastery Columns")
    else:
        # Both "bar" and "map" export a super-readable topic mastery chart with status color badges
        img = _render_horizontal_bar(items, title, "Topic Mastery & Status", lang=lang)
    return _to_bytes(img, fmt=fmt)


def export_mastery_progress_image(
    mastery_rows: list[dict[str, Any]],
    topic_titles: dict[str, str],
    chart_type: str = "bar",
    lang: str = "en",
    fmt: str = "PNG",
) -> bytes:
    """Export Evidence-Based Topic Mastery chart in the selected style as PNG or JPG."""
    items = [
        (
            topic_titles.get(m["topic_id"], m["topic_id"]),
            float(m.get("mastery_score", 0.0)),
            STATUS_COLORS.get(m.get("status", "not_started"), "#64748B"),
        )
        for m in mastery_rows
    ]
    status_counts: dict[str, int] = {}
    for m in mastery_rows:
        st = m.get("status", "not_started")
        status_counts[st] = status_counts.get(st, 0) + 1

    title = "موضوع کے لحاظ سے مہارت" if lang == "ur" else "Evidence-Based Topic Mastery (%)"
    if chart_type == "donut":
        img = _render_donut_chart(status_counts, title, "Mastery Status Distribution", lang=lang)
    elif chart_type == "radar":
        img = _render_radar_chart(items, title, "Mastery Radar View")
    elif chart_type == "column":
        img = _render_vertical_bar(items, title, "Mastery Column Chart")
    else:
        img = _render_horizontal_bar(items, title, "Topic Mastery Bars", lang=lang)
    return _to_bytes(img, fmt=fmt)


def export_improvement_graph_image(
    attempts: list[dict[str, Any]],
    chart_type: str = "line",
    lang: str = "en",
    fmt: str = "PNG",
) -> bytes:
    """Export Student Performance & Improvement Graph as PNG or JPG."""
    ordered = [a for a in reversed(attempts) if float(a.get("objective_possible", 0)) > 0]
    points = [
        (
            f"#{i + 1} ({a.get('assessment_type', 'quiz')})",
            float(a.get("objective_percentage", 0.0)),
            "#D99B52" if a.get("assessment_type") == "test" else "#4F8A8B",
        )
        for i, a in enumerate(ordered)
    ]
    title = "طالب علم کی کارکردگی اور بہتری" if lang == "ur" else "Student Performance & Improvement Graph"
    if chart_type == "bar":
        img = _render_vertical_bar(points, title, "Assessment Scores (Bar View)")
    else:
        img = _render_line_trend(points, title, "Assessment Score Trajectory")
    return _to_bytes(img, fmt=fmt)
