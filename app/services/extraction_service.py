import os
import pdfplumber
import PyPDF2
import pytesseract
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

        # 1️⃣ Try pdfplumber
        try:
            with pdfplumber.open(file_path) as pdf:
                page_count = len(pdf.pages)
                for page in pdf.pages:
                    text += page.extract_text() or ""
        except:
            pass

        # 2️⃣ Try PyPDF2 if text small
        if len(text.strip()) < 50:
            try:
                reader = PyPDF2.PdfReader(file_path)
                page_count = len(reader.pages)
                for page in reader.pages:
                    text += page.extract_text() or ""
            except:
                pass

        # 3️⃣ OCR fallback if still small
        if len(text.strip()) < 50:
            try:
                images = convert_from_path(file_path)
                page_count = len(images)

                for img in images:
                    text += pytesseract.image_to_string(img)
            except Exception as e:
                print("OCR failed:", e)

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