"""Export AI Tutor chat conversations to Text (.txt), Image (.png), and PDF (.pdf)."""

from __future__ import annotations

import io
import textwrap
from datetime import datetime, timezone
from typing import Any

from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int = 16) -> ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def export_chat_as_text(messages: list[dict[str, Any]], title: str = "AI Tutor Chat") -> bytes:
    """Export chat history as clean UTF-8 plain text."""
    lines = [
        f"=== {title} ===",
        f"Exported: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "=" * 54,
        "",
    ]
    for msg in messages:
        who = "Student" if msg.get("sender") == "learner" else "AI Tutor"
        ts = str(msg.get("created_at") or "")[:16]
        header = f"[{who}]" + (f" ({ts})" if ts else "")
        lines.append(header)
        lines.append(str(msg.get("content") or "").strip())
        if msg.get("provider_used"):
            lines.append(f"  -- Source: {msg['provider_used']} ({msg.get('model_used') or 'curriculum'})")
        lines.append("")
    return "\n".join(lines).encode("utf-8")


def _render_chat_pages(messages: list[dict[str, Any]], title: str = "AI Tutor Chat") -> list[Image.Image]:
    """Render chat messages onto clean, crisp Pillow pages (for both PNG and PDF export)."""
    width = 920
    margin = 36
    max_page_h = 1280
    font_title = _load_font(22)
    font_meta = _load_font(13)
    font_body = _load_font(16)
    line_h = 24

    # Pre-wrap all blocks
    blocks: list[tuple[str, list[str], str]] = []
    for msg in messages:
        who = "Student" if msg.get("sender") == "learner" else "AI Tutor"
        raw_txt = str(msg.get("content") or "").strip()
        wrapped: list[str] = []
        for para in raw_txt.splitlines() or [""]:
            if not para.strip():
                wrapped.append("")
            else:
                wrapped.extend(textwrap.wrap(para, width=76) or [""])
        meta = f"Source: {msg['provider_used']}" if msg.get("provider_used") else ""
        blocks.append((who, wrapped, meta))

    pages: list[Image.Image] = []

    def _new_page(page_num: int) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
        img = Image.new("RGB", (width, max_page_h), "#F7F9F7")
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, width, 74], fill="#3A6F70")
        draw.text((margin, 16), f"AI Tutor — {title}"[:68], fill="#FFFFFF", font=font_title)
        draw.text(
            (margin, 46),
            f"Exported {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}  |  Page {page_num}",
            fill="#E2F1F0",
            font=font_meta,
        )
        return img, draw, 94

    img, draw, y = _new_page(1)
    for who, wrapped, meta in blocks:
        box_h = 34 + len(wrapped) * line_h + (20 if meta else 8)
        if y + box_h > max_page_h - margin and y > 120:
            pages.append(img.crop((0, 0, width, min(max_page_h, y + 24))))
            img, draw, y = _new_page(len(pages) + 1)

        is_student = who == "Student"
        bg = "#EAF3F2" if is_student else "#FFFFFF"
        border = "#B9D4D1" if is_student else "#DCE5E1"
        draw.rounded_rectangle([margin, y, width - margin, y + box_h], radius=12, fill=bg, outline=border, width=2)
        draw.text((margin + 16, y + 10), who, fill="#1F3A3D" if is_student else "#3A6F70", font=font_meta)
        cy = y + 30
        for ln in wrapped:
            if cy > max_page_h - 36:
                break
            draw.text((margin + 16, cy), ln, fill="#24343B", font=font_body)
            cy += line_h
        if meta and cy <= max_page_h - 24:
            draw.text((margin + 16, cy + 2), meta, fill="#5A6B72", font=font_meta)
        y += box_h + 14

    pages.append(img.crop((0, 0, width, min(max_page_h, max(240, y + 24)))))
    return pages


def export_chat_as_png(messages: list[dict[str, Any]], title: str = "AI Tutor Chat") -> bytes:
    """Export chat history as a crisp PNG image."""
    pages = _render_chat_pages(messages, title=title)
    if len(pages) == 1:
        combined = pages[0]
    else:
        total_h = sum(p.height for p in pages)
        combined = Image.new("RGB", (pages[0].width, total_h), "#F7F9F7")
        cur_y = 0
        for p in pages:
            combined.paste(p, (0, cur_y))
            cur_y += p.height
    buf = io.BytesIO()
    combined.save(buf, format="PNG")
    return buf.getvalue()


def export_chat_as_pdf(messages: list[dict[str, Any]], title: str = "AI Tutor Chat") -> bytes:
    """Export chat history as a multi-page PDF document."""
    pages = _render_chat_pages(messages, title=title)
    buf = io.BytesIO()
    pages[0].save(buf, format="PDF", save_all=True, append_images=pages[1:], resolution=144.0)
    return buf.getvalue()
