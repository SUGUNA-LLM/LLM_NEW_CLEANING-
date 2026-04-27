import json
import os
import re
import time
import asyncio
from datetime import datetime
from enum import Enum
from typing import Optional
from threading import Lock

from filelock import FileLock, Timeout as FileLockTimeout
from tqdm import tqdm

from app.services.s3_service import S3Service
from app.services.extraction_service import ExtractionService
from app.services.legal_extraction_service import LegalExtractionService
from app.services.ocr_correction_service import OCRCorrectionService
from app.services.legal_structure_service import LegalStructureService
from app.services.classification_service import ClassificationService
from app.services.pii_service import PIIService
from app.services import text_normalization_service
from app.services.text_cleaning_service import TextCleaningService
from app.services.hashing_service import HashingService
from app.services.validation_service import ValidationService
from app.services.logging_service import LoggingService
from app.services.lock_service import LockService
from app.services import db_service
from app.services import json_builder
from app.services import webhook_service
from app.services.markdown_service import json_to_markdown
from app.services.pdf_service import markdown_to_pdf
import tiktoken
from app.config import settings

from app.metrics import (
    TOTAL_PROCESSED,
    DUPLICATES_SKIPPED,
    REVIEWED,
    FAILED_DOCS,
    PROCESSING_TIME_SECONDS,
)

SUPPORTED_EXTENSIONS = [
    ".pdf", ".txt", ".doc", ".docx",
    ".xls", ".xlsx",
    ".ppt", ".pptx",
    ".json", ".xml",
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"
]


class ProcessingState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    ERROR = "error"


class ProcessingService:
    def __init__(self):
        self.s3 = S3Service()
        self.extractor = ExtractionService()
        self.legal_extractor = LegalExtractionService(
            tesseract_cmd=settings.TESSERACT_CMD
        )
        self.ocr_corrector = OCRCorrectionService()
        self.legal_structurer = LegalStructureService()
        self.classifier = ClassificationService()
        self.pii_service = PIIService()
        self.cleaner = TextCleaningService()
        self.hashing = HashingService()
        self.validation = ValidationService()
        self.logger = LoggingService()

        self._state_lock = Lock()

        os.makedirs("temp", exist_ok=True)
        os.makedirs("output", exist_ok=True)
        os.makedirs("logs", exist_ok=True)

        self.is_processing = False
        self.current_state = ProcessingState.IDLE
        self.current_stage: Optional[str] = None
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
        self.error: Optional[str] = None

        self.stats = {
            "processed": 0,
            "review": 0,
            "duplicates": 0,
            "failed": 0,
            "total": 0,
        }

        # status throttling
        self._status_cache = None
        self._status_cache_ts = 0.0

    # ---------------------------------------------------------
    # STATUS
    # ---------------------------------------------------------

    def get_status(self) -> dict:
        now = time.time()
        # throttle status to reduce polling load
        if self._status_cache and (now - self._status_cache_ts) < 1.0:
            return self._status_cache

        status = {
            "is_processing": self.is_processing,
            "current_state": self.current_state.value,
            "current_stage": self.current_stage,
            "last_run": self.start_time.isoformat() + "Z" if self.start_time else None,
            "stats": self.stats.copy(),
            "error": self.error,
        }
        self._status_cache = status
        self._status_cache_ts = now
        return status

    def _reset_state(self):
        with self._state_lock:
            self.is_processing = True
            self.current_state = ProcessingState.RUNNING
            self.start_time = datetime.utcnow()
            self.error = None
            self.stats = dict(processed=0, review=0, duplicates=0, failed=0, total=0)

    def _finalize_state(self, error=None):
        with self._state_lock:
            self.end_time = datetime.utcnow()
            self.is_processing = False
            self.current_stage = None

            if error:
                self.current_state = ProcessingState.ERROR
                self.error = error
            else:
                self.current_state = ProcessingState.IDLE

    # ---------------------------------------------------------
    # FILE TRIAGE
    # ---------------------------------------------------------

    def process_unprocessed_files(self, session_id: str = None) -> list:
        prefix = f"raw/unprocessed/{session_id}/" if session_id else "raw/unprocessed/"
        files_list = self.s3.list_files(prefix)
        files_to_iterate = [f for f in files_list if not f.endswith("/")].copy()
        
        total_to_process = len(files_to_iterate)
        processed_count = 0
        success_count = 0
        fail_count = 0

        print(f"[PIPELINE] Segregation phase (Triage) started. Total files: {total_to_process}")

        results = []
        pbar = tqdm(files_to_iterate, desc="Triage", unit="file")

        for file_key in pbar:
            local_path = None
            filename = os.path.basename(file_key)
            try:
                self.logger.log_event("file_segregation_started", filename)
                local_path = os.path.join("temp", filename)
                extension = os.path.splitext(filename)[1].lower()

                if extension not in SUPPORTED_EXTENSIONS:
                    msg = f"Unsupported extension: {extension}"
                    self._handle_file_failure(
                        file_key, "triage_validation", msg, session_id=session_id
                    )
                    results.append({"file": filename, "status": "failed_unsupported"})
                    processed_count += 1
                    pbar.set_description(f"Triage | Success: {success_count} Fail: {self.stats['failed']}")
                    continue

                # File size check
                file_size = self.s3.get_file_size(file_key)
                if file_size > settings.MAX_FILE_SIZE:
                    msg = f"File exceeds 500MB limit: {file_size} bytes"
                    self._handle_file_failure(
                        file_key,
                        "triage_validation",
                        msg,
                        subfolder="size_limit",
                        session_id=session_id,
                    )
                    results.append({"file": filename, "status": "failed_size_limit"})
                    processed_count += 1
                    pbar.set_description(f"Triage | Success: {success_count} Fail: {self.stats['failed']}")
                    continue

                if not self.s3.download_file(file_key, local_path):
                    self._handle_file_failure(
                        file_key, "triage_download", "S3 download failed", session_id=session_id
                    )
                    results.append({"file": filename, "status": "download_failed"})
                    processed_count += 1
                    continue

                # Do NOT extract during triage (extraction must happen once in processing pipeline)
                is_book = file_size >= getattr(settings, "BOOK_FILE_SIZE_THRESHOLD", 20 * 1024 * 1024)
                if is_book:
                    dest_key = f"raw/books/{session_id}/{filename}" if session_id else f"raw/books/{filename}"
                    self.s3.move_file(file_key, dest_key)
                    results.append({"file": filename, "status": "moved_to_books"})
                else:
                    dest_key = f"raw/documents/{session_id}/{filename}" if session_id else f"raw/documents/{filename}"
                    self.s3.move_file(file_key, dest_key)
                    results.append({"file": filename, "status": "moved_to_documents"})
                
                success_count += 1
                processed_count += 1
                self.logger.log_event("file_segregation_completed", filename)
                pbar.set_description(f"Triage | Success: {success_count} Fail: {self.stats['failed']}")
            
            except Exception as e:
                self._handle_file_failure(
                    file_key, "triage_structural", str(e), session_id=session_id
                )
                results.append({"file": filename, "status": "error", "error": str(e)})
                processed_count += 1
                pbar.set_description(f"Triage | Success: {success_count} Fail: {self.stats['failed']}")
            finally:
                if local_path and os.path.exists(local_path):
                    try:
                        os.remove(local_path)
                    except Exception:
                        pass

        print(f"Phase Segregation Completed - Total: {total_to_process}, Processed: {processed_count} (Success: {success_count}, Fail: {self.stats['failed']})")
        if processed_count != total_to_process:
            self.logger.log_error(f"CRITICAL: Mismatch in triage count! Expected {total_to_process}, Got {processed_count}")

        if self.stats["total"] == 0:
            self.stats["total"] = len(results)

        return results

    def _is_book(self, text: str, page_count: int, filename: str = "") -> bool:
        """
        Improved book detection logic using scoring.
        - Table of Contents: +2
        - Chapter titles: +2
        - Section headings: +1
        - Average page length > threshold: +1
        """
        lowered_text = text.lower()
        lowered_filename = filename.lower()
        
        book_score = 0
        
        # 1. Table of Contents
        if "table of contents" in lowered_text or "index" in lowered_text:
            book_score += 2
            
        # 2. Chapter titles
        if re.search(r"chapter\s+\d+", lowered_text) or re.search(r"chapter\s+[ivxldcm]+", lowered_text):
            book_score += 2
            
        # 3. Section headings
        if re.search(r"section\s+\d+", lowered_text):
            book_score += 1
            
        # 4. Page count / length threshold
        if page_count >= 50 or len(text) > 50000:
            book_score += 1
            
        # 5. Filename hints
        if "book" in lowered_filename or "vol" in lowered_filename:
            book_score += 2

        self.logger.info(f"Book detection score: {book_score} for {filename}")
        return book_score >= 2

    # ---------------------------------------------------------
    # FULL PIPELINE
    # ---------------------------------------------------------

    def run_full_pipeline(self, session_id: str = None):
        """Execution of the full document processing pipeline with strict verification."""
        try:
            self._reset_state()
            start_ts = time.time()
            print(f"\n{'='*60}")
            print(f"PIPELINE START: {session_id or 'default'}")
            print(f"{'='*60}\n")

            # Phase 1: (optional) Segregation without extraction
            self.current_stage = "Triage (Segregation - no extraction)"
            self.process_unprocessed_files(session_id=session_id)

            # Gather all files (documents + books) and process in one unified pipeline
            doc_prefix = f"raw/documents/{session_id}/" if session_id else "raw/documents/"
            book_prefix = f"raw/books/{session_id}/" if session_id else "raw/books/"
            
            docs_to_process = [f for f in self.s3.list_files(doc_prefix) if not f.endswith("/") and "/duplicate/" not in f]
            books_to_process = [f for f in self.s3.list_files(book_prefix) if not f.endswith("/") and "/duplicate/" not in f]
            
            initial_count = len(docs_to_process) + len(books_to_process)
            self.stats["total"] = initial_count
            print(f"\n[PHASE] Unified processing started. Total items: {initial_count}\n")

            all_keys = docs_to_process + books_to_process
            if all_keys:
                self.current_stage = "Processing files (parallel)"
                self._process_keys_parallel(all_keys, session_id)

            # Final Verification
            total_finished = self.stats["processed"] + self.stats["failed"] + self.stats["duplicates"] + self.stats["review"]
            
            print(f"\n{'='*60}")
            print(f"PIPELINE COMPLETED")
            print(f"Expected: {initial_count}, Finished: {total_finished}")
            print(f"Success: {self.stats['processed']} | Review: {self.stats['review']} | Duplicates: {self.stats['duplicates']} | Failed: {self.stats['failed']}")
            print(f"{'='*60}\n")
            
            if total_finished != initial_count:
                self.logger.log_error(f"CRITICAL: Final pipeline mismatch! Expected {initial_count}, Got {total_finished}")

            PROCESSING_TIME_SECONDS.observe(time.time() - start_ts)

        except Exception as e:
            msg = f"Pipeline structural failure: {str(e)}"
            print(msg)
            self.error = msg
        finally:
            self._finalize_state(error=self.error)
            webhook_service.emit(
                "pipeline.completed",
                {
                    "session_id": session_id,
                    "stats": self.stats.copy(),
                    "error": self.error,
                },
            )

    def _process_keys_parallel(self, file_keys: list[str], session_id: str | None = None) -> list:
        """Process many S3 keys in parallel (threaded) with asyncio gather."""
        async def runner():
            sem = asyncio.Semaphore(int(getattr(settings, "MAX_CONCURRENT_FILES", 4)))
            async def one(key: str):
                async with sem:
                    filename = os.path.basename(key)
                    return await asyncio.to_thread(
                        self._process_single_file, key, filename, session_id
                    )
            tasks = [one(k) for k in file_keys]
            return await asyncio.gather(*tasks)

        try:
            results = asyncio.run(runner())
        except RuntimeError:
            # if already in an event loop (rare in background threads), fallback sequential
            results = [
                self._process_single_file(k, os.path.basename(k), session_id)
                for k in file_keys
            ]

        # Update global stats from per-file results (avoid races inside threads)
        for r in results:
            status = (r or {}).get("status")
            if status == "duplicate_skipped":
                self.stats["duplicates"] += 1
                DUPLICATES_SKIPPED.inc()
            elif status == "processed":
                if (r or {}).get("processing_status") == "AUTO_APPROVED":
                    self.stats["processed"] += 1
                    TOTAL_PROCESSED.inc()
                else:
                    self.stats["review"] += 1
                    REVIEWED.inc()
            elif status and status.startswith("failed"):
                # failures are counted by _handle_file_failure already
                pass
        return results

    # ---------------------------------------------------------
    # DOCUMENT PROCESSING
    # ---------------------------------------------------------

    def process_documents(self, session_id: str = None):
        prefix = f"raw/documents/{session_id}/" if session_id else "raw/documents/"
        files_list = self.s3.list_files(prefix)
        files_to_iterate = [f for f in files_list if not f.endswith("/") and "/duplicate/" not in f].copy()
        
        total_to_process = len(files_to_iterate)
        processed_count = 0
        success_count = 0
        fail_count = 0

        print(f"[PIPELINE] Document processing started. Total: {total_to_process}")

        results = []
        pbar = tqdm(files_to_iterate, desc="Documents", unit="file")

        for file_key in pbar:
            filename = os.path.basename(file_key)
            try:
                self.logger.log_event("file_processing_started", filename)
                result = self._process_single_file(file_key, filename, session_id)
                results.append(result)

                status = result.get("status")
                if status == "duplicate_skipped":
                    self.stats["duplicates"] += 1
                    DUPLICATES_SKIPPED.inc()
                    success_count += 1
                elif status == "processed":
                    if result.get("processing_status") == "AUTO_APPROVED":
                        self.stats["processed"] += 1
                        TOTAL_PROCESSED.inc()
                    else:
                        self.stats["review"] += 1
                        REVIEWED.inc()
                    success_count += 1
                else:
                    # _process_single_document handles its own failures internally
                    pass
                
                processed_count += 1
                pbar.set_description(f"Documents | Success: {success_count} Fail: {self.stats['failed']}")
            except Exception as e:
                self._handle_file_failure(
                    file_key, "document_processing_loop", str(e), session_id=session_id
                )
                results.append({"file": filename, "status": "error", "error": str(e)})
                processed_count += 1
                pbar.set_description(f"Documents | Success: {success_count} Fail: {self.stats['failed']}")

        print(f"Phase Documents Completed - Total: {total_to_process}, Processed: {processed_count} (Success: {success_count}, Fail: {self.stats['failed']})")
        if processed_count != total_to_process:
            self.logger.log_error(f"CRITICAL: Mismatch in document count! Expected {total_to_process}, Got {processed_count}")

        return results

    # ---------------------------------------------------------
    # ROUTING (STRICT files/ prefix)
    # ---------------------------------------------------------

    @staticmethod
    def _normalize_doc_subdomain(sub_domain: str) -> str:
        sd = (sub_domain or "").strip().lower()
        if sd in ("notice", "reply", "order"):
            return sd
        return "others"

    @staticmethod
    def _book_category(filename: str, text: str) -> str:
        combined = f"{filename} {text[:4000]}".lower()
        if any(k in combined for k in ("gst", "income tax", "tds", "tax", "taxation", "itr", "gstr")):
            return "taxation"
        if any(k in combined for k in ("act", "rule", "rules", "section", "court", "legal", "law", "judgment", "judgement")):
            return "law"
        if any(k in combined for k in ("finance", "financial", "balance sheet", "p&l", "profit and loss", "bank")):
            return "finance"
        if any(k in combined for k in ("audit", "auditor", "statutory audit", "internal audit")):
            return "audit"
        return "uncategorized"

    def _process_single_document(
        self, file_key: str, filename: str, session_id: str | None = None
    ):
        """Backward-compatible wrapper (documents use the unified pipeline)."""
        return self._process_single_file(file_key, filename, session_id)

    def _process_single_file(
        self, file_key: str, filename: str, session_id: str | None = None
    ):
        """Unified pipeline: extract → clean → normalize → PII → classify → validate → JSON → MD → PDF → store outputs."""
        start_ts = time.time()
        start_ms = int(start_ts * 1000)
        local_path = os.path.join("temp", filename)
        json_path = ""
        md_path = ""
        pdf_path = ""
        pdf_generated = False
        original_key_cleaned = None
        timings_ms = {}

        def check_timeout():
            # Allow books to run longer (OCR + large text). Default is 120s for documents.
            timeout_s = float(getattr(settings, "PROCESSING_TIMEOUT", 120))
            if is_book:
                timeout_s = float(getattr(settings, "BOOK_PROCESSING_TIMEOUT", timeout_s * 4))
            if time.time() - start_ts > timeout_s:
                raise TimeoutError("Processing timeout exceeded")

        try:
            # Books are not a separate pipeline; we only adjust behavior.
            is_book = ("raw/books/" in file_key) or ("/books/" in file_key)

            check_timeout()
            if not self.s3.download_file(file_key, local_path):
                self._handle_file_failure(
                    file_key, "download", "S3 download failed", session_id=session_id
                )
                return {"file": filename, "status": "failed_download"}

            check_timeout()
            # For legal books/acts, do layout-preserving extraction via PyMuPDF blocks + OCR fallback.
            if is_book and filename.lower().endswith(".pdf"):
                t0 = time.perf_counter()
                extraction = self.legal_extractor.extract_pdf_with_layout(
                    local_path, ocr_trigger_chars=int(getattr(settings, "OCR_TRIGGER_CHARS", 200))
                )
                raw_text = extraction.get("text", "")
                timings_ms["extraction_ms"] = int((time.perf_counter() - t0) * 1000)
            else:
                try:
                    t0 = time.perf_counter()
                    raw_text, _ = self.extractor.extract_text(local_path)
                    extraction = {"text": raw_text, "page_count": None, "blocks": []}
                    timings_ms["extraction_ms"] = int((time.perf_counter() - t0) * 1000)
                except Exception as e:
                    self._handle_file_failure(
                        file_key, "extraction", str(e), session_id=session_id
                    )
                    return {"file": filename, "status": "failed_extraction", "error": str(e)}

            if not raw_text or len(raw_text.strip()) == 0:
                self._handle_file_failure(
                    file_key,
                    "extraction",
                    "Extraction failed: empty content",
                    session_id=session_id,
                )
                return {"file": filename, "status": "failed_extraction"}

            check_timeout()
            t0 = time.perf_counter()
            # Keep legal structure: do not collapse newlines aggressively for books.
            if is_book:
                clean_text = self.ocr_corrector.correct(raw_text)
                clean_text = self.cleaner.clean(clean_text)
            else:
                clean_text = self.cleaner.clean(raw_text)
            timings_ms["cleaning_ms"] = int((time.perf_counter() - t0) * 1000)

            check_timeout()
            t0 = time.perf_counter()
            if is_book:
                # preserve newlines for structure parsing; only build classification text when needed
                normalized_output = {
                    "clean_text": clean_text,
                    "normalized_for_classification": " ".join(clean_text.split()).lower(),
                }
            else:
                normalized_output = text_normalization_service.normalize_text(clean_text)
            timings_ms["normalization_ms"] = int((time.perf_counter() - t0) * 1000)

            check_timeout()
            t0 = time.perf_counter()
            if is_book:
                # For statutes/acts, PII is not typically present; keep text untouched.
                self.logger.info("Processing as BOOK — Skipping PII redaction")
                pii_result = {"redaction_log": []}
                pii_cleaned = clean_text
            else:
                pii_result = self.pii_service.redact(clean_text)
                pii_cleaned = pii_result["clean_text"]
            timings_ms["pii_ms"] = int((time.perf_counter() - t0) * 1000)

            check_timeout()
            t0 = time.perf_counter()
            force_type = "book" if is_book else None
            classification = self.classifier.classify_document(
                pii_cleaned,
                filename,
                force_type=force_type,
            )
            domain = classification.get("domain", "OTHER").lower()
            sub_domain = classification.get("sub_domain", "OTHER").lower()
            classification_confidence = float(classification.get("confidence", 0))
            timings_ms["classification_ms"] = int((time.perf_counter() - t0) * 1000)

            if classification.get("llm_failed"):
                self.logger.warning(
                    f"LLM unavailable for {filename} — using rule-based classification only."
                )

            # Books may be classified as LEGAL/BOOK; do not fail validation for that.
            # For non-book documents, restrict to supported tax domains.
            if not is_book:
                valid_domains = ["gst", "tds", "it", "roc"]
                rd = str(classification.get("rule_domain", "OTHER")).lower()
                llm_failed = bool(classification.get("llm_failed"))
                if domain not in valid_domains:
                    if llm_failed and domain == "other" and rd == "other":
                        self._handle_file_failure(
                            file_key,
                            "validation",
                            f"Invalid domain: {domain}",
                            session_id=session_id,
                        )
                        return {"file": filename, "status": "failed_invalid_domain"}
                    if not llm_failed:
                        self._handle_file_failure(
                            file_key,
                            "validation",
                            f"Invalid domain: {domain}",
                            session_id=session_id,
                        )
                        return {"file": filename, "status": "failed_invalid_domain"}

            t0 = time.perf_counter()
            validation_confidence = self.validation.adjust_confidence(
                domain, sub_domain, classification_confidence, pii_cleaned
            )
            timings_ms["validation_ms"] = int((time.perf_counter() - t0) * 1000)

            check_timeout()
            file_hash = self.hashing.generate_hash(pii_cleaned)

            cleaned_prefix = self.s3.cleaned_prefix(file_hash)
            original_prefix = self.s3.original_prefix(file_hash)
            marker_key = f"{cleaned_prefix}cleaned.json"
            if self.s3.object_exists(marker_key):
                dup_folder = "books" if is_book else "documents"
                self.s3.move_file(file_key, f"raw/{dup_folder}/duplicate/{filename}")
                self.logger.log_event("duplicate_detected", filename)
                db_service.upsert_processed(
                    {
                        "doc_id": file_hash,
                        "filename": filename,
                        "domain": None,
                        "sub_domain": None,
                        "confidence": int(validation_confidence),
                        "processing_status": "DUPLICATE",
                        "is_duplicate": 1,
                        "is_book": 1 if is_book else 0,
                        "llm_failed": 0,
                        "entities_removed": 0,
                        "s3_json": None,
                        "s3_md": None,
                        "s3_pdf": None,
                        "s3_original": None,
                        "duration_ms": 0,
                        "session_id": session_id,
                        "processed_at": datetime.utcnow().isoformat() + "Z",
                        "error": None,
                    }
                )
                return {
                    "file": filename,
                    "status": "duplicate_skipped",
                    "doc_id": file_hash,
                    "file_hash": file_hash,
                    "confidence": int(validation_confidence),
                }

            threshold = settings.CONFIDENCE_THRESHOLD
            processing_status = "AUTO_APPROVED" if int(validation_confidence) >= threshold else "REVIEW"

            t0 = time.perf_counter()
            if is_book:
                # Structure parsing + footnotes separation (basic heuristic from blocks)
                footnotes = []
                for b in (extraction.get("blocks") or []):
                    txt = (b.get("text") or "").strip()
                    if not txt:
                        continue
                    # heuristic: footnotes are often short lines with leading digits/* and near end of page
                    if re.match(r"^\s*(\*+|\d+[\.\)])\s+\S+", txt) and len(txt) < 240:
                        footnotes.append(txt)
                legal_structure = self.legal_structurer.parse(pii_cleaned)
                structured_json = json_builder.build_legal_document_structured(
                    filename=filename,
                    file_hash=file_hash,
                    clean_text=pii_cleaned,
                    legal_structure=legal_structure,
                    footnotes=footnotes,
                    extraction=extraction,
                )
            else:
                structured_json = json_builder.build_document_structured(
                    domain=domain,
                    sub_domain=sub_domain,
                    clean_text=pii_cleaned,
                    filename=filename,
                    file_hash=file_hash,
                    classification_confidence=int(classification_confidence),
                    validation_adjusted_confidence=int(validation_confidence),
                    processing_status=processing_status,
                    entities_removed=0 if is_book else len(pii_result.get("redaction_log", [])),
                )
            timings_ms["json_ms"] = int((time.perf_counter() - t0) * 1000)

            lock_path = os.path.join("temp", f"cleaned_{file_hash}.lock")
            os.makedirs("temp", exist_ok=True)
            safe_orig = os.path.basename(filename)
            json_path = os.path.join("temp", f"{file_hash}_cleaned.json")
            md_path = os.path.join("temp", f"{file_hash}_cleaned.md")
            pdf_path = os.path.join("temp", f"{file_hash}_cleaned.pdf")

            file_lock = FileLock(lock_path)
            try:
                file_lock.acquire(timeout=float(settings.PROCESSING_TIMEOUT))
            except FileLockTimeout:
                self._handle_file_failure(
                    file_key,
                    "lock_timeout",
                    "Could not acquire cleaned/ write lock",
                    session_id=session_id,
                )
                return {"file": filename, "status": "error", "error": "lock_timeout"}

            try:
                if self.s3.object_exists(marker_key):
                    dup_folder = "books" if is_book else "documents"
                    self.s3.move_file(file_key, f"raw/{dup_folder}/duplicate/{filename}")
                    self.logger.log_event("duplicate_detected", filename)
                    db_service.upsert_processed(
                        {
                            "doc_id": file_hash,
                            "filename": filename,
                            "domain": None,
                            "sub_domain": None,
                            "confidence": int(validation_confidence),
                            "processing_status": "DUPLICATE",
                            "is_duplicate": 1,
                            "is_book": 1 if is_book else 0,
                            "llm_failed": 0,
                            "entities_removed": 0,
                            "s3_json": None,
                            "s3_md": None,
                            "s3_pdf": None,
                            "s3_original": None,
                            "duration_ms": 0,
                            "session_id": session_id,
                            "processed_at": datetime.utcnow().isoformat() + "Z",
                            "error": None,
                        }
                    )
                    return {
                        "file": filename,
                        "status": "duplicate_skipped",
                        "doc_id": file_hash,
                        "file_hash": file_hash,
                        "confidence": int(validation_confidence),
                    }

                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(structured_json, f, ensure_ascii=False, indent=2)

                md_content = json_to_markdown(structured_json)
                with open(md_path, "w", encoding="utf-8") as f:
                    f.write(md_content)

                pdf_generated = False
                try:
                    markdown_to_pdf(md_content, pdf_path)
                    pdf_generated = True
                except Exception as e:
                    # PDF generation is a best-effort artifact. Missing optional PDF deps
                    # (e.g., `weasyprint`, `xhtml2pdf`) should not fail the whole pipeline.
                    self.logger.log_error(
                        f"PDF generation failed for {filename}", error=str(e)
                    )

                if not self.s3.upload_file_verified(json_path, f"{cleaned_prefix}cleaned.json"):
                    raise RuntimeError("S3 upload failed: cleaned.json")
                if not self.s3.upload_file_verified(md_path, f"{cleaned_prefix}cleaned.md"):
                    raise RuntimeError("S3 upload failed: cleaned.md")
                if pdf_generated:
                    if not self.s3.upload_file_verified(pdf_path, f"{cleaned_prefix}cleaned.pdf"):
                        raise RuntimeError("S3 upload failed: cleaned.pdf")
                # Original file: store in BOTH places so the bucket UI next to cleaned.* is complete:
                # - cleaned/{doc_id}/original.<ext>  (same folder as json/md/pdf)
                # - original/{doc_id}/original.<ext> (archive layout)
                _root, orig_ext = os.path.splitext(safe_orig)
                orig_ext = orig_ext or ".bin"
                original_key_cleaned = f"{cleaned_prefix}original{orig_ext}"
                original_key_archive = f"{original_prefix}original{orig_ext}"
                if not self.s3.upload_file_verified(local_path, original_key_cleaned):
                    raise RuntimeError("S3 upload failed: original file (cleaned prefix)")
                if not self.s3.upload_file_verified(local_path, original_key_archive):
                    raise RuntimeError("S3 upload failed: original file (original prefix)")

                # ---------------------------------------------------------
                # EXTRA: store artifacts with original filename in hash folder
                # Keep original.pdf / cleaned.pdf / cleaned.md / cleaned.json as-is.
                # Add: cleaned/{doc_id}/{<original_stem>}.pdf|.md|.json (copies)
                # ---------------------------------------------------------
                try:
                    original_filename = structured_json.get("original_filename") or filename
                    stem, ext = os.path.splitext(os.path.basename(original_filename))
                    if stem:
                        src_json = f"{cleaned_prefix}cleaned.json"
                        src_md = f"{cleaned_prefix}cleaned.md"
                        dst_json = f"{cleaned_prefix}{stem}.json"
                        dst_md = f"{cleaned_prefix}{stem}.md"
                        self.s3.copy_file(src_json, dst_json)
                        self.s3.copy_file(src_md, dst_md)
                        if pdf_generated:
                            src_pdf = f"{cleaned_prefix}cleaned.pdf"
                            dst_pdf = f"{cleaned_prefix}{stem}.pdf"
                            self.s3.copy_file(src_pdf, dst_pdf)
                except Exception:
                    # best-effort; do not fail processing
                    pass

                # ---------------------------------------------------------
                # STRICT ROUTING: files/documents/* or files/books/*
                # Always route the CLEANED PDF using ORIGINAL FILE NAME (no rename).
                # We COPY (not move) so cleaned/{doc_id} stays intact as requested.
                # ---------------------------------------------------------
                try:
                    original_filename = structured_json.get("original_filename") or filename
                    original_filename = os.path.basename(original_filename)
                    dom_upper = str(domain or "").strip().upper()

                    routed_key = None
                    final_classification = None

                    if dom_upper in ("GST", "IT", "TDS", "ROC"):
                        sd = self._normalize_doc_subdomain(sub_domain)
                        final_classification = f"{dom_upper} - {sd}"
                        routed_key = f"files/documents/{dom_upper}/{sd}/{original_filename}"
                    elif str(domain or "").strip().lower() == "legal" and str(sub_domain or "").strip().lower() == "book":
                        cat = self._book_category(original_filename, pii_cleaned)
                        final_classification = f"Book - {cat}"
                        routed_key = f"files/books/{cat}/{original_filename}"
                    else:
                        final_classification = "UNCLEAR"
                        routed_key = f"files/documents/failed/{original_filename}"

                    if pdf_generated:
                        self.s3.copy_file(f"{cleaned_prefix}cleaned.pdf", routed_key)
                except Exception:
                    # best-effort; do not fail processing
                    pass

                if not self.s3.delete_file(file_key):
                    self.logger.warning(f"Could not remove raw object after ingest: {file_key}")
            finally:
                if file_lock.is_locked:
                    try:
                        file_lock.release()
                    except Exception:
                        pass

            duration_ms = int(time.time() * 1000) - start_ms
            self.logger.log_processed_file(
                filename=filename,
                file_hash=file_hash,
                domain=domain,
                sub_domain=sub_domain,
                confidence=int(validation_confidence),
                processing_status=processing_status,
                duration_ms=duration_ms,
                additional_fields=timings_ms,
            )

            db_service.upsert_processed(
                {
                    "doc_id": file_hash,
                    "filename": filename,
                    "domain": domain,
                    "sub_domain": sub_domain,
                    "confidence": int(validation_confidence),
                    "processing_status": processing_status,
                    "is_duplicate": 0,
                    "is_book": 1 if is_book else 0,
                    "llm_failed": 1 if classification.get("llm_failed") else 0,
                    "entities_removed": len(pii_result.get("redaction_log", [])),
                    "s3_json": self.s3.s3_uri(f"{cleaned_prefix}cleaned.json"),
                    "s3_md": self.s3.s3_uri(f"{cleaned_prefix}cleaned.md"),
                    "s3_pdf": self.s3.s3_uri(f"{cleaned_prefix}cleaned.pdf")
                    if pdf_generated
                    else None,
                    "s3_original": self.s3.s3_uri(original_key_cleaned)
                    if original_key_cleaned
                    else None,
                    "duration_ms": duration_ms,
                    "session_id": session_id,
                    "processed_at": datetime.utcnow().isoformat() + "Z",
                    "error": None,
                }
            )

            self.logger.log_event("file_processing_completed", filename)

            classification_label = f"{domain}/{sub_domain}"
            return {
                "file": filename,
                "status": "processed",
                "doc_id": file_hash,
                "s3_paths": {
                    "json": self.s3.s3_uri(f"{cleaned_prefix}cleaned.json"),
                    "md": self.s3.s3_uri(f"{cleaned_prefix}cleaned.md"),
                    "pdf": self.s3.s3_uri(f"{cleaned_prefix}cleaned.pdf") if pdf_generated else None,
                    "original": self.s3.s3_uri(original_key_cleaned),
                    "original_archive": self.s3.s3_uri(original_key_archive),
                },
                "classification": classification_label,
                "processing_status": processing_status,
                "confidence": int(validation_confidence),
                "file_hash": file_hash,
                "timings_ms": timings_ms,
            }

        except TimeoutError as e:
            self._handle_file_failure(
                file_key,
                "processing_timeout",
                str(e),
                subfolder="timeout",
                session_id=session_id,
            )
            return {"file": filename, "status": "error_timeout", "error": str(e)}
        except Exception as e:
            self._handle_file_failure(file_key, "processing", str(e), session_id=session_id)
            return {"file": filename, "status": "error", "error": str(e)}
        finally:
            for p in (local_path, json_path, md_path, pdf_path):
                if p and os.path.exists(p):
                    try:
                        os.remove(p)
                    except Exception:
                        pass

    # ---------------------------------------------------------
    # BOOK PROCESSING
    # ---------------------------------------------------------

    def process_books(self, session_id: str = None):
        prefix = f"raw/books/{session_id}/" if session_id else "raw/books/"
        files_list = self.s3.list_files(prefix)
        files_to_iterate = [f for f in files_list if not f.endswith("/") and "/duplicate/" not in f].copy()
        
        total_to_process = len(files_to_iterate)
        processed_count = 0
        success_count = 0
        fail_count = 0

        print(f"[PIPELINE] Book processing started. Total: {total_to_process}")

        results = []
        pbar = tqdm(files_to_iterate, desc="Books", unit="file")

        for file_key in pbar:
            filename = os.path.basename(file_key)
            try:
                self.logger.log_event("file_processing_started", filename)
                result = self._process_single_file(file_key, filename, session_id)
                results.append(result)

                status = result.get("status")
                if status == "processed":
                    if result.get("processing_status") == "AUTO_APPROVED":
                        self.stats["processed"] += 1
                        TOTAL_PROCESSED.inc()
                    else:
                        self.stats["review"] += 1
                        REVIEWED.inc()
                    success_count += 1
                elif status == "duplicate_skipped":
                    self.stats["duplicates"] += 1
                    DUPLICATES_SKIPPED.inc()
                    success_count += 1
                
                processed_count += 1
                pbar.set_description(f"Books | Success: {success_count} Fail: {self.stats['failed']}")
            except Exception as e:
                self._handle_file_failure(
                    file_key, "book_processing_loop", str(e), session_id=session_id
                )
                results.append({"file": filename, "status": "error", "error": str(e)})
                processed_count += 1
                pbar.set_description(f"Books | Success: {success_count} Fail: {self.stats['failed']}")

        print(f"Phase Books Completed - Total: {total_to_process}, Processed: {processed_count} (Success: {success_count}, Fail: {self.stats['failed']})")
        if processed_count != total_to_process:
            self.logger.log_error(f"CRITICAL: Mismatch in book count! Expected {total_to_process}, Got {processed_count}")

        return results

    def _process_single_book(
        self, file_key: str, filename: str, session_id: str | None = None
    ):
        """Backward-compatible wrapper (books use the unified pipeline)."""
        return self._process_single_file(file_key, filename, session_id)

    # ---------------------------------------------------------
    # BOOK TEXT CLEAN
    # ---------------------------------------------------------

    def _clean_book_text(self, text: str) -> str:

        cleaned = []

        for line in text.split("\n"):

            line = line.strip()

            if line.isdigit() or len(line) < 3:
                continue

            cleaned.append(line)

        return "\n".join(cleaned)

    # ---------------------------------------------------------
    # ERROR HANDLING
    # ---------------------------------------------------------

    def _handle_file_failure(
        self,
        file_key: str,
        stage: str,
        reason: str,
        subfolder: str = "",
        session_id: str | None = None,
    ):
        """Unified failure handling for files. Ensures metrics, logging, and S3 move."""
        filename = os.path.basename(file_key)
        
        # 1. Update Metrics (Critical)
        self.stats["failed"] += 1
        FAILED_DOCS.inc()
        
        # 2. Structured Logging (Standardized)
        self.logger.log_event(
            event="file_processing_failed",
            filename=filename,
            stage=stage,
            error=reason
        )
        
        # Detailed error log
        self.logger.warning(f"File moved to failed folder")
        self.logger.log_error(f"Processing failed for {filename}", stage=stage, error=reason)

        db_service.insert_failed(
            filename=filename,
            stage=stage,
            error=reason,
            session_id=session_id,
        )

        # 3. Move File to failed/ (Guaranteed)
        try:
            dest_key = f"raw/failed/{subfolder}/{filename}" if subfolder else f"raw/failed/{filename}"
            self.s3.move_file(file_key, dest_key)
        except Exception as e:
            self.logger.log_error(f"Failed to move {filename} to failed/ folder", error=str(e))

    # ---------------------------------------------------------
    # LOCK-AWARE WRAPPERS
    # ---------------------------------------------------------

    def _run_full_pipeline_with_lock(self, session_id: str, lock):
        try:
            self.run_full_pipeline(session_id=session_id)
        finally:
            if lock:
                lock.release()

    def _run_doc_pipeline_with_lock(self, session_id: str, lock):
        try:
            self._reset_state()
            self.process_documents(session_id=session_id)
            self._finalize_state()
        finally:
            if lock:
                lock.release()

    def _run_book_pipeline_with_lock(self, session_id: str, lock):
        try:
            self._reset_state()
            self.process_books(session_id=session_id)
            self._finalize_state()
        finally:
            if lock:
                lock.release()

    def _run_pipeline_with_lock_release(self, lock):
        try:
            self.run_full_pipeline()
        finally:
            if lock:
                lock.release()