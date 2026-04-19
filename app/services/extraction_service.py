import os
import pdfplumber
import PyPDF2
import pytesseract
import time
import json
import magic
import pandas as pd
import subprocess
from PIL import Image
from pdf2image import convert_from_path
import unicodedata
from app.config import settings
import hashlib
from typing import Dict, Tuple


class ExtractionService:
    def __init__(self):
        # Set Tesseract path
        pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        
        self.min_threshold = settings.MIN_TEXT_EXTRACTED
        self.ocr_trigger_chars = max(int(getattr(settings, "OCR_TRIGGER_CHARS", 200)), 1)
        # In-memory cache: file_sha256 -> (text, page_count)
        self._cache: Dict[str, Tuple[str, int]] = {}
        # Common MIME types to format mapping
        self.mime_map = {
            "application/pdf": "pdf",
            "text/plain": "txt",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
            "application/msword": "doc",
            "application/vnd.ms-excel": "xls",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
            "text/csv": "csv",
            "application/json": "json",
            "text/xml": "xml",
            "application/xml": "xml",
            "image/jpeg": "image",
            "image/png": "image",
            "image/gif": "image",
            "image/bmp": "image",
            "image/webp": "image"
        }

    def detect_file_type(self, file_path: str) -> str:
        """Detect file type using MIME first, then extension."""
        try:
            mime_type = magic.from_file(file_path, mime=True)
            # Check if MIME is in our map
            if mime_type in self.mime_map:
                return self.mime_map[mime_type]
        except Exception as e:
            print(f"MIME detection failed: {e}")

        # Fallback to extension
        ext = os.path.splitext(file_path)[1].lower()
        return ext.strip(".")

    def _sha256_file(self, file_path: str) -> str:
        h = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    def extract_text(self, file_path: str, file_hash: str = None):
        """Main entry point for text extraction with robust fallback logic, caching, and retries."""
        filename = os.path.basename(file_path)
        cache_key = file_hash or self._sha256_file(file_path)
        cached = self._cache.get(cache_key)
        if cached:
            text, page_count = cached
            print(f"[EXTRACTION CACHE HIT] {filename} | Length: {len(text)}")
            return text, page_count
        
        for attempt in range(1, settings.MAX_RETRIES + 1):
            try:
                file_type = self.detect_file_type(file_path)
                print(f"[EXTRACTION] Processing {filename} as type: {file_type} (Attempt {attempt})")
                
                text, page_count = "", 0
                method_used = "standard"

                # 1. Primary Extraction Phase
                if file_type == "pdf":
                    text, page_count = self._extract_pdf(file_path)
                    method_used = "pdf_plumber/pypdf"
                elif file_type == "docx":
                    text, page_count = self._extract_docx(file_path)
                    method_used = "python-docx"
                elif file_type == "doc":
                    text, page_count = self._extract_doc(file_path)
                    method_used = "textract/conversion"
                elif file_type in ["xls", "xlsx"]:
                    text, page_count = self._extract_excel(file_path)
                    method_used = "pandas"
                elif file_type == "csv":
                    text, page_count = self._extract_csv(file_path)
                    method_used = "pandas"
                elif file_type == "json":
                    text, page_count = self._extract_json(file_path)
                    method_used = "json_parse"
                elif file_type == "xml":
                    text, page_count = self._extract_xml(file_path)
                    method_used = "xml_parse"
                elif file_type == "image":
                    text = self._extract_image(file_path)
                    page_count = 1
                    method_used = "pytesseract_ocr"
                elif file_type == "txt":
                    text = self._extract_txt(file_path)
                    page_count = 1
                    method_used = "direct_read"
                else:
                    # Fallback for unknown types - try reading as text
                    text = self._extract_txt(file_path)
                    page_count = 1
                    method_used = "fallback_direct_read"

                # 2. Fallback / Low-Text Phase
                extracted_len = len(text.strip()) if text else 0
                if file_type == "pdf" and extracted_len < self.ocr_trigger_chars:
                    print(
                        f"[WARNING] Low-text PDF extraction for {filename} "
                        f"(len={extracted_len} < {self.ocr_trigger_chars}). Triggering OCR fallback..."
                    )
                    text = (text or "") + "\n" + self._extract_pdf_ocr(file_path)
                    page_count = page_count or 1
                    method_used = "pdf_plumber/pypdf + ocr_fallback"
                elif (not text) or extracted_len == 0:
                    print(f"[WARNING] Empty extraction for {filename}. Triggering fallback...")
                    if file_type == "doc":
                        text = self._extract_doc_via_conversion(file_path)
                        page_count = 1
                        method_used = "doc_conversion_soffice"

                # 3. Validation - Raise if empty
                if not text or len(text.strip()) == 0:
                    print(f"[EXTRACTION FAILED] {filename} | Method: {method_used} | Reason: empty content")
                    raise Exception("Extraction failed: empty content")

                # 3. Post-processing
                if text:
                    text = self._normalize_encoding(text)
                    text = unicodedata.normalize("NFKC", text)

                print(f"[EXTRACTION SUCCESS] {filename} | Length: {len(text)} | Method: {method_used}")
                self._cache[cache_key] = (text, page_count)
                return text, page_count

            except Exception as e:
                print(f"[EXTRACTION ERROR] {filename} (Attempt {attempt}): {str(e)}")
                if attempt == settings.MAX_RETRIES:
                    raise e
                time.sleep(2 ** (attempt - 1))

    # ---------------------------------------------------------
    # PDF Extraction with OCR fallback
    # ---------------------------------------------------------
    def _extract_pdf(self, file_path: str):
        text = ""
        page_count = 0
        try:
            with pdfplumber.open(file_path) as pdf:
                page_count = len(pdf.pages)
                for pno, page in enumerate(pdf.pages, start=1):
                    try:
                        page_text = page.extract_text() or ""
                        text += page_text
                    except Exception:
                        continue
        except Exception:
            try:
                reader = PyPDF2.PdfReader(file_path)
                page_count = len(reader.pages)
                for page in reader.pages:
                    text += page.extract_text() or ""
            except Exception:
                pass

        return text, page_count

    def _extract_pdf_ocr(self, file_path: str):
        """Full OCR fallback for PDF."""
        text = ""
        try:
            # Get page count
            try:
                with pdfplumber.open(file_path) as pdf:
                    pages = len(pdf.pages)
            except Exception:
                pages = 1
            
            for pno in range(1, pages + 1):
                text += self._ocr_single_page(file_path, pno)
        except Exception as e:
            print(f"Full PDF OCR failed: {e}")
        return text

    def _ocr_single_page(self, file_path: str, page_num: int) -> str:
        """Helper to OCR a single page of a PDF."""
        try:
            images = convert_from_path(file_path, first_page=page_num, last_page=page_num)
            if images:
                return pytesseract.image_to_string(images[0])
        except Exception:
            pass
        return ""

    # ---------------------------------------------------------
    # WORD Extraction (.docx, .doc)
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

    def _extract_doc(self, file_path: str):
        """Try textract first, then fallback to conversion."""
        text = ""
        try:
            import textract
            # textract might not be installed or might fail
            text = textract.process(file_path).decode("utf-8")
        except ImportError:
            print("[INFO] textract not installed. Falling back to LibreOffice conversion.")
            text = self._extract_doc_via_conversion(file_path)
        except Exception as e:
            print(f"[ERROR] textract failed for .doc: {e}")
            text = self._extract_doc_via_conversion(file_path)
        
        return text, 1

    def _extract_doc_via_conversion(self, file_path: str):
        """Convert .doc to .docx using LibreOffice then extract."""
        temp_dir = "temp"
        os.makedirs(temp_dir, exist_ok=True)
        filename = os.path.basename(file_path)
        docx_filename = os.path.splitext(filename)[0] + ".docx"
        docx_path = os.path.join(temp_dir, docx_filename)

        # Potential soffice paths
        soffice_paths = [
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
            "soffice"
        ]
        
        soffice_bin = None
        for path in soffice_paths:
            try:
                # Simple check if path exists or 'soffice' is in PATH
                if os.path.exists(path) or path == "soffice":
                    soffice_bin = path
                    break
            except: continue

        if not soffice_bin:
            print("[ERROR] LibreOffice (soffice) not found! Cannot convert .doc to .docx. Please install LibreOffice.")
            return ""

        try:
            # --headless --convert-to docx --outdir temp path
            print(f"[INFO] Attempting .doc conversion using: {soffice_bin}")
            cmd = [soffice_bin, "--headless", "--convert-to", "docx", "--outdir", temp_dir, file_path]
            result = subprocess.run(cmd, check=True, capture_output=True)
            
            if os.path.exists(docx_path):
                text, _ = self._extract_docx(docx_path)
                try: os.remove(docx_path)
                except: pass
                if not text or len(text.strip()) == 0:
                    print(f"[WARNING] LibreOffice conversion succeeded but extracted text is empty for {filename}")
                return text
            else:
                print(f"[ERROR] LibreOffice conversion failed: docx file not created. {result.stderr.decode()}")
        except Exception as e:
            print(f"[ERROR] LibreOffice conversion failed: {e}")
        
        return ""

    # ---------------------------------------------------------
    # Tabular Extraction (.xls, .xlsx, .csv)
    # ---------------------------------------------------------
    def _extract_excel(self, file_path: str):
        try:
            # Read all sheets
            dfs = pd.read_excel(file_path, sheet_name=None)
            text = ""
            for sheet_name, df in dfs.items():
                text += f"\nSheet: {sheet_name}\n"
                text += df.to_string(index=False)
            return text, len(dfs)
        except Exception as e:
            print(f"Excel extraction failed: {e}")
            return "", 0

    def _extract_csv(self, file_path: str):
        try:
            df = pd.read_csv(file_path)
            return df.to_string(index=False), 1
        except Exception as e:
            print(f"CSV extraction failed: {e}")
            return "", 0

    # ---------------------------------------------------------
    # Structured Data (.json, .xml)
    # ---------------------------------------------------------
    def _extract_json(self, file_path: str):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return json.dumps(data, indent=2), 1
        except Exception as e:
            print(f"JSON extraction failed: {e}")
            return "", 0

    def _extract_xml(self, file_path: str):
        try:
            import xml.etree.ElementTree as ET
            tree = ET.parse(file_path)
            root = tree.getroot()
            # Crude way to get all text
            text = ET.tostring(root, encoding="unicode", method="text")
            return text, 1
        except Exception as e:
            print(f"XML extraction failed: {e}")
            return "", 0

    def _extract_image(self, file_path: str):
        """Perform OCR on an image file."""
        try:
            img = Image.open(file_path)
            return pytesseract.image_to_string(img)
        except Exception as e:
            print(f"Image OCR failed: {e}")
            return ""

    # ---------------------------------------------------------
    # TXT Extraction
    # ---------------------------------------------------------
    def _extract_txt(self, file_path: str):
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        except Exception:
            return ""

    def _normalize_encoding(self, text: str) -> str:
        """Fixes common encoding corruption where UTF-8 is decoded as Latin-1."""
        try:
            return text.encode("latin1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return text