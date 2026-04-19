import os
from dataclasses import dataclass
from typing import List, Dict, Any, Tuple


@dataclass(frozen=True)
class PageBlock:
    page: int
    bbox: Tuple[float, float, float, float]  # x0,y0,x1,y1
    text: str


class LegalExtractionService:
    """PDF extraction optimized for legal documents.

    - Uses PyMuPDF for text-based PDFs with layout blocks.
    - Falls back to OCR per page when text is insufficient.
    - Returns both linearized text and structured blocks.
    """

    def __init__(self, tesseract_cmd: str | None = None):
        # keep dependency optional at import time
        import pytesseract

        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        self._pytesseract = pytesseract

    def extract_pdf_with_layout(
        self,
        file_path: str,
        ocr_trigger_chars: int = 200,
        dpi: int = 300,
    ) -> Dict[str, Any]:
        import fitz  # PyMuPDF

        doc = fitz.open(file_path)
        blocks: List[PageBlock] = []
        page_count = doc.page_count

        for i in range(page_count):
            page = doc.load_page(i)
            page_dict = page.get_text("dict")
            page_blocks_text = []

            for b in page_dict.get("blocks", []):
                if b.get("type") != 0:  # only text blocks
                    continue
                bbox = tuple(b.get("bbox", (0, 0, 0, 0)))
                lines = []
                for line in b.get("lines", []):
                    spans = [s.get("text", "") for s in line.get("spans", [])]
                    line_text = "".join(spans).strip()
                    if line_text:
                        lines.append(line_text)
                text = "\n".join(lines).strip()
                if text:
                    blocks.append(PageBlock(page=i + 1, bbox=bbox, text=text))
                    page_blocks_text.append(text)

            page_text = "\n\n".join(page_blocks_text).strip()
            if len(page_text) < ocr_trigger_chars:
                ocr_text = self._ocr_page(page, dpi=dpi)
                if ocr_text:
                    blocks.append(PageBlock(page=i + 1, bbox=(0, 0, page.rect.width, page.rect.height), text=ocr_text))

        # Linearized text (keep paragraph breaks)
        linear_text = "\n\n".join(b.text for b in blocks if b.text).strip()
        return {
            "text": linear_text,
            "page_count": page_count,
            "blocks": [b.__dict__ for b in blocks],
        }

    def _ocr_page(self, page, dpi: int = 300) -> str:
        import fitz

        # Render page to image
        mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img_bytes = pix.tobytes("png")

        from PIL import Image
        import io

        img = Image.open(io.BytesIO(img_bytes))
        return (self._pytesseract.image_to_string(img) or "").strip()

