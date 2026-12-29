"""Code 128 barcode & QR code generators (no credentials/confidential data encoded)."""

from __future__ import annotations

import io
import re

_SAFE_CODE_RE = re.compile(r"[^A-Za-z0-9\-_.:/]")


def sanitize_identifier_code(raw: str) -> str:
    """Restrict barcode/QR payloads to safe non-sensitive business identifiers."""
    cleaned = _SAFE_CODE_RE.sub("", (raw or "").strip())[:64]
    if not cleaned:
        raise ValueError("Invalid identifier for barcode/QR generation")
    return cleaned


def generate_code128_svg(code_value: str) -> bytes:
    """Generate Code 128 barcode as SVG bytes."""
    import barcode  # type: ignore[import-untyped]
    from barcode.writer import SVGWriter  # type: ignore[import-untyped]

    safe = sanitize_identifier_code(code_value)
    buf = io.BytesIO()
    code128 = barcode.get("code128", safe, writer=SVGWriter())
    code128.write(buf)
    return buf.getvalue()


def generate_qr_png(code_value: str) -> bytes:
    """Generate QR code image as PNG bytes."""
    import qrcode  # type: ignore[import-untyped]

    safe = sanitize_identifier_code(code_value)
    img = qrcode.make(safe)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_label_pdf(title: str, code_value: str) -> bytes:
    """Generate printable inventory label PDF using ReportLab."""
    from reportlab.graphics.barcode import code128 as rl_code128  # type: ignore[import-untyped]
    from reportlab.lib.pagesizes import letter  # type: ignore[import-untyped]
    from reportlab.pdfgen import canvas  # type: ignore[import-untyped]

    safe = sanitize_identifier_code(code_value)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, 720, title[:80])
    c.setFont("Helvetica", 11)
    c.drawString(50, 700, f"ID: {safe}")
    bar = rl_code128.Code128(safe, barHeight=40, barWidth=1.4)
    bar.drawOn(c, 50, 645)
    c.showPage()
    c.save()
    return buf.getvalue()
