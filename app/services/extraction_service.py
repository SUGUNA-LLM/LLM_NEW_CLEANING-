import os
import pdfplumber
import PyPDF2
import pytesseract
import time
from PIL import Image
from pdf2image import convert_from_path
import unicodedata


pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

class ExtractionService:

    def extract_text(self, file_path: str):
        extension = os.path.splitext(file_path)[1].lower()

        text, page_count = "", 0
        if extension == ".pdf":
            text, page_count = self._extract_pdf(file_path)
        elif extension in [".txt", ".json"]:
            text = self._extract_txt(file_path)
            page_count = 1
        elif extension == ".docx":
            text, page_count = self._extract_docx(file_path)

        # Normalize encoding and Unicode after extraction
        if text:
            # Fix Latin-1 to UTF-8 corruption
            text = self._normalize_encoding(text)
            # Apply NFKC normalization
            text = unicodedata.normalize("NFKC", text)

        return text, page_count

    # ---------------------------------------------------------
    # PDF Extraction with OCR fallback
    # ---------------------------------------------------------
    def _extract_pdf(self, file_path: str):

        text = ""
        page_count = 0
        # 1️⃣ Try pdfplumber page-by-page (memory-friendly)
        try:
            with pdfplumber.open(file_path) as pdf:
                page_count = len(pdf.pages)
                for pno, page in enumerate(pdf.pages, start=1):
                    try:
                        page_text = page.extract_text() or ""
                        text += page_text
                        # If page extraction produced little text, attempt lightweight OCR for that page
                        if len(page_text.strip()) < 20:
                            # OCR fallback for single page to avoid converting whole PDF
                            for attempt in range(1, 4):
                                try:
                                    images = convert_from_path(file_path, first_page=pno, last_page=pno)
                                    if images:
                                        text += pytesseract.image_to_string(images[0])
                                    break
                                except Exception:
                                    if attempt == 3:
                                        break
                                    time.sleep(0.5 * (2 ** (attempt - 1)))
                    except Exception:
                        # continue with other pages even if one page fails
                        continue
        except Exception:
            # fallback to PyPDF2 if pdfplumber fails
            try:
                reader = PyPDF2.PdfReader(file_path)
                page_count = len(reader.pages)
                for page in reader.pages:
                    text += page.extract_text() or ""
            except Exception:
                pass

        # If still minimal text, try OCR across pages in a streaming manner (per-page)
        if len(text.strip()) < 50:
            try:
                # convert per page to reduce memory usage
                try:
                    # first get page count using pdfplumber if possible
                    with pdfplumber.open(file_path) as pdf:
                        page_count = len(pdf.pages)
                except Exception:
                    page_count = page_count or 0

                for pno in range(1, max(1, page_count) + 1):
                    for attempt in range(1, 4):
                        try:
                            images = convert_from_path(file_path, first_page=pno, last_page=pno)
                            if images:
                                text += pytesseract.image_to_string(images[0])
                            break
                        except Exception:
                            if attempt == 3:
                                break
                            time.sleep(0.5 * (2 ** (attempt - 1)))
            except Exception:
                pass

        return text, page_count

    # ---------------------------------------------------------
    # DOCX Extraction
    # ---------------------------------------------------------
    def _extract_docx(self, file_path: str):
        try:
            from docx import Document

            doc = Document(file_path)
            text = "\n".join([p.text for p in doc.paragraphs])
            return text, 1
        except Exception as e:
            print(f"DOCX extraction failed: {e}")
            return "", 0

    # ---------------------------------------------------------
    # TXT & JSON Extraction
    # ---------------------------------------------------------
    def _extract_txt(self, file_path: str):
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        except:
            return ""

    def _normalize_encoding(self, text: str) -> str:
        """Fixes common encoding corruption where UTF-8 is decoded as Latin-1."""
        try:
            # Try to fix the corrupted characters style by re-encoding as latin1 and decoding as utf-8
            return text.encode("latin1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return text