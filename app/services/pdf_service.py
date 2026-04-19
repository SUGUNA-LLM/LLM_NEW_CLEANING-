"""Markdown to PDF for archival / PageIndex-style consumption."""

import os

import markdown2


def markdown_to_pdf(md_text: str, output_path: str) -> None:
    """Render Markdown to PDF via HTML.

    Note: On Windows, WeasyPrint can be brittle depending on its PDF backend deps.
    We prefer xhtml2pdf first (pure-Python + reportlab) and fall back to WeasyPrint.
    """
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    html_content = markdown2.markdown(md_text)
    html_doc = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"/></head><body>{html_content}</body></html>"""
    # 1) Try xhtml2pdf first
    try:
        from xhtml2pdf import pisa

        with open(output_path, "wb") as dest:
            status = pisa.CreatePDF(html_doc, dest=dest, encoding="utf-8")
        if not status or status.err:
            raise RuntimeError("PDF generation failed (xhtml2pdf)")
        return
    except Exception:
        pass

    # 2) Fallback to WeasyPrint
    try:
        from weasyprint import HTML

        HTML(string=html_doc).write_pdf(output_path)
        return
    except Exception:
        pass

    # 3) Last-resort fallback (pure Python): dump text into a PDF via reportlab.
    # This guarantees a PDF artifact even when HTML renderers aren't available.
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(output_path, pagesize=A4)
    width, height = A4
    left = 40
    top = height - 40
    line_height = 12

    # Use markdown source (not HTML) for predictable output.
    y = top
    c.setFont("Helvetica", 10)
    for raw_line in md_text.splitlines():
        line = raw_line.rstrip("\n")
        if not line.strip():
            y -= line_height
        else:
            # Basic wrapping
            max_chars = 110
            chunks = [line[i : i + max_chars] for i in range(0, len(line), max_chars)]
            for chunk in chunks:
                if y < 40:
                    c.showPage()
                    c.setFont("Helvetica", 10)
                    y = top
                c.drawString(left, y, chunk)
                y -= line_height

    c.save()
