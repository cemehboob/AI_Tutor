"""Export AI Tutor chat conversations to Text (.txt), Image (.png), and PDF (.pdf).

Supports both English (LTR) and Urdu (RTL with proper Arabic/Urdu glyph shaping via
arabic-reshaper + python-bidi and bundled Amiri-Regular.ttf / DejaVuSans.ttf fonts).
"""

from __future__ import annotations

import io
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

try:
    import arabic_reshaper
    from bidi.algorithm import get_display as _bidi_get_display
except Exception:  # pragma: no cover
    arabic_reshaper = None
    _bidi_get_display = None

_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"


def _has_urdu_or_arabic(text: str) -> bool:
    for ch in text:
        code = ord(ch)
        if (
            0x0600 <= code <= 0x06FF
            or 0x0750 <= code <= 0x077F
            or 0x08A0 <= code <= 0x08FF
            or 0xFB50 <= code <= 0xFDFF
            or 0xFE70 <= code <= 0xFEFF
        ):
            return True
    return False


def _load_font(size: int = 16, urdu: bool = False) -> ImageFont.ImageFont:
    if urdu:
        candidates = [
            str(_FONTS_DIR / "Amiri-Regular.ttf"),
            "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
            "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
            str(_FONTS_DIR / "DejaVuSans.ttf"),
        ]
    else:
        candidates = [
            str(_FONTS_DIR / "DejaVuSans.ttf"),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            str(_FONTS_DIR / "Amiri-Regular.ttf"),
        ]
    for path in candidates:
        try:
            if Path(path).exists():
                return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def _clean_markdown(text: str) -> str:
    """Remove raw Markdown formatting markers (**bold**, ### headings) for clean PNG/PDF rendering."""
    cleaned_lines: list[str] = []
    for line in text.splitlines():
        ln = re.sub(r"^\s*#{1,6}\s+", "", line)
        ln = ln.replace("**", "").replace("__", "")
        cleaned_lines.append(ln)
    return "\n".join(cleaned_lines)


def _shape_rtl(line: str) -> str:
    """Shape Urdu/Arabic letters into connected presentation forms and reorder for RTL display."""
    if not line or not _has_urdu_or_arabic(line):
        return line
    if arabic_reshaper is not None and _bidi_get_display is not None:
        try:
            reshaped = arabic_reshaper.reshape(line)
            return _bidi_get_display(reshaped)
        except Exception:
            return line
    return line


def _wrap_by_pixel_width(text: str, font: ImageFont.ImageFont, max_width: int, is_rtl: bool) -> list[str]:
    """Wrap logical paragraphs so each rendered line fits cleanly within max_width pixels."""
    wrapped: list[str] = []
    for para in text.splitlines() or [""]:
        stripped = para.strip()
        if not stripped:
            wrapped.append("")
            continue
        words = stripped.split(" ")
        current: list[str] = []
        for word in words:
            trial = " ".join(current + [word]) if current else word
            measured = _shape_rtl(trial) if is_rtl else trial
            if font.getlength(measured) <= max_width or not current:
                current.append(word)
            else:
                line_text = " ".join(current)
                wrapped.append(_shape_rtl(line_text) if is_rtl else line_text)
                current = [word]
        if current:
            line_text = " ".join(current)
            wrapped.append(_shape_rtl(line_text) if is_rtl else line_text)
    return wrapped or [""]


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
    pad_x = 18
    max_text_w = width - 2 * (margin + pad_x)
    max_page_h = 1280

    header_has_urdu = _has_urdu_or_arabic(title)
    font_title = _load_font(22, urdu=header_has_urdu)
    font_meta = _load_font(13, urdu=False)
    font_body_en = _load_font(16, urdu=False)
    font_body_ur = _load_font(21, urdu=True)
    line_h_en = 25
    line_h_ur = 34

    header_title = title if title.lower().startswith("ai tutor") else f"AI Tutor — {title}"
    header_title = header_title[:72]
    if header_has_urdu:
        header_title = _shape_rtl(header_title)

    # Pre-wrap all blocks with script-aware font & RTL shaping
    # Each block: (who, wrapped_lines, meta, is_rtl)
    blocks: list[tuple[str, list[str], str, bool]] = []
    for msg in messages:
        who = "Student" if msg.get("sender") == "learner" else "AI Tutor"
        raw_txt = _clean_markdown(str(msg.get("content") or "").strip())
        is_rtl = _has_urdu_or_arabic(raw_txt)
        body_font = font_body_ur if is_rtl else font_body_en
        wrapped = _wrap_by_pixel_width(raw_txt, body_font, max_text_w, is_rtl=is_rtl)
        meta = f"Source: {msg['provider_used']}" if msg.get("provider_used") else ""
        blocks.append((who, wrapped, meta, is_rtl))

    pages: list[Image.Image] = []

    def _new_page(page_num: int) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
        img = Image.new("RGB", (width, max_page_h), "#F7F9F7")
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, width, 78], fill="#3A6F70")
        draw.text((margin, 14), header_title, fill="#FFFFFF", font=font_title)
        draw.text(
            (margin, 48),
            f"Exported {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}  |  Page {page_num}",
            fill="#E2F1F0",
            font=font_meta,
        )
        return img, draw, 96

    img, draw, y = _new_page(1)
    for who, wrapped, meta, is_rtl in blocks:
        line_h = line_h_ur if is_rtl else line_h_en
        body_font = font_body_ur if is_rtl else font_body_en
        box_h = 36 + len(wrapped) * line_h + (22 if meta else 10)
        if y + box_h > max_page_h - margin and y > 120:
            pages.append(img.crop((0, 0, width, min(max_page_h, y + 24))))
            img, draw, y = _new_page(len(pages) + 1)

        is_student = who == "Student"
        bg = "#EAF3F2" if is_student else "#FFFFFF"
        border = "#B9D4D1" if is_student else "#DCE5E1"
        draw.rounded_rectangle([margin, y, width - margin, y + box_h], radius=12, fill=bg, outline=border, width=2)
        draw.text((margin + pad_x, y + 10), who, fill="#1F3A3D" if is_student else "#3A6F70", font=font_meta)
        cy = y + 32
        for ln in wrapped:
            if cy > max_page_h - 36:
                break
            if is_rtl and ln:
                lw = body_font.getlength(ln)
                tx = max(margin + pad_x, width - margin - pad_x - lw)
            else:
                tx = margin + pad_x
            draw.text((tx, cy), ln, fill="#24343B", font=body_font)
            cy += line_h
        if meta and cy <= max_page_h - 24:
            draw.text((margin + pad_x, cy + 4), meta, fill="#5A6B72", font=font_meta)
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
