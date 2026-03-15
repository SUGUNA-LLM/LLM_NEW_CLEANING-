import os
import time
from datetime import datetime
from enum import Enum
from typing import Optional
from threading import Lock

from tqdm import tqdm

from app.services.s3_service import S3Service
from app.services.extraction_service import ExtractionService
from app.services.classification_service import ClassificationService
from app.services.csv_service import CSVService
from app.services.pii_service import PIIService
from app.services.text_normalization_service import normalize_text
from app.services.text_cleaning_service import TextCleaningService
from app.services.hashing_service import HashingService
from app.services.validation_service import ValidationService
from app.services.logging_service import LoggingService
from app.services.lock_service import LockService
from app.services import json_builder
from app.config import settings

from app.metrics import (
    TOTAL_PROCESSED,
    DUPLICATES_SKIPPED,
    REVIEWED,
    FAILED_DOCS,
    PROCESSING_TIME_SECONDS,
)

SUPPORTED_EXTENSIONS = [".pdf", ".txt", ".json", ".docx"]


class ProcessingState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    ERROR = "error"


class ProcessingService:
    def __init__(self):
        self.s3 = S3Service()
        self.extractor = ExtractionService()
        self.classifier = ClassificationService()
        self.csv_service = CSVService()
        self.pii_service = PIIService()
        self.cleaner = TextCleaningService()
        self.hashing = HashingService()
        self.validation = ValidationService()
        self.logger = LoggingService()
        self.lock_service = LockService(lock_path="processing.lock")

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

    # ---------------------------------------------------------
    # STATUS
    # ---------------------------------------------------------

    def get_status(self) -> dict:
        return {
            "is_processing": self.is_processing,
            "current_state": self.current_state.value,
            "current_stage": self.current_stage,
            "last_run": self.start_time.isoformat() + "Z" if self.start_time else None,
            "stats": self.stats.copy(),
            "error": self.error,
        }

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
        files = self.s3.list_files(prefix)

        results = []

        for file_key in tqdm(files, desc="Segregating files", unit="file"):

            if file_key.endswith("/"):
                continue

            filename = os.path.basename(file_key)
            extension = os.path.splitext(filename)[1].lower()

            if extension not in SUPPORTED_EXTENSIONS:
                self.s3.move_file(file_key, f"raw/others/{filename}")
                results.append({"file": filename, "status": "moved_to_others"})
                continue

            local_path = os.path.join("temp", filename)

            if not self.s3.download_file(file_key, local_path):
                self.s3.move_file(file_key, f"raw/failed/{filename}")
                results.append({"file": filename, "status": "download_failed"})
                continue

            text, page_count = self.extractor.extract_text(local_path)

            if len(text.strip()) < 50:
                self.s3.move_file(file_key, f"raw/failed/{filename}")
                results.append({"file": filename, "status": "text_extraction_failed"})
                continue

            if self._is_book(text, page_count):
                dest_key = f"raw/books/{session_id}/{filename}" if session_id else f"raw/books/{filename}"
                self.s3.move_file(file_key, dest_key)
                results.append({"file": filename, "status": "moved_to_books"})
            else:
                dest_key = f"raw/documents/{session_id}/{filename}" if session_id else f"raw/documents/{filename}"
                self.s3.move_file(file_key, dest_key)
                results.append({"file": filename, "status": "moved_to_documents"})

        if self.stats["total"] == 0:
            self.stats["total"] = len(results)

        return results

    def _is_book(self, text: str, page_count: int) -> bool:

        lowered = text.lower()
        indicators = ["chapter", "table of contents", "index", "isbn", "edition", "preface"]

        found = sum(kw in lowered for kw in indicators)

        return (page_count >= 100 or len(text) >= 20000) and found >= 2

    # ---------------------------------------------------------
    # FULL PIPELINE
    # ---------------------------------------------------------

    def run_full_pipeline(self, session_id: str = None):

        try:
            self._reset_state()
            start_ts = time.time()

            self.current_stage = "Processing uploaded files"
            self.process_unprocessed_files(session_id=session_id)

            doc_prefix = f"raw/documents/{session_id}/" if session_id else "raw/documents/"
            book_prefix = f"raw/books/{session_id}/" if session_id else "raw/books/"
            
            files = self.s3.list_files(doc_prefix)
            books = self.s3.list_files(book_prefix)
            self.stats["total"] = len(files) + len(books)

            self.current_stage = "Processing documents"
            self.process_documents(session_id=session_id)

            self.current_stage = "Processing books"
            self.process_books(session_id=session_id)

            PROCESSING_TIME_SECONDS.observe(time.time() - start_ts)

            self._finalize_state()

        except Exception as e:
            self._finalize_state(error=str(e))
            raise

    # ---------------------------------------------------------
    # DOCUMENT PROCESSING
    # ---------------------------------------------------------

    def process_documents(self, session_id: str = None):

        prefix = f"raw/documents/{session_id}/" if session_id else "raw/documents/"
        files = self.s3.list_files(prefix)

        results = []

        if self.stats["total"] == 0:
            self.stats["total"] = len(files)

        for file_key in tqdm(files, desc="Documents", unit="file"):

            if file_key.endswith("/") or "/duplicate/" in file_key:
                continue

            filename = os.path.basename(file_key)

            try:

                result = self._process_single_document(file_key, filename)
                results.append(result)

                status = result["status"]

                if status == "duplicate_skipped":
                    self.stats["duplicates"] += 1
                    DUPLICATES_SKIPPED.inc()

                elif status == "document_processed":

                    if result.get("processing_status") == "AUTO_APPROVED":
                        self.stats["processed"] += 1
                        TOTAL_PROCESSED.inc()
                    else:
                        self.stats["review"] += 1
                        REVIEWED.inc()

                elif status in ("download_failed", "invalid_text"):
                    self.stats["failed"] += 1
                    FAILED_DOCS.inc()

            except Exception as e:

                self.stats["failed"] += 1
                FAILED_DOCS.inc()

                results.append(
                    {"file": filename, "status": "error", "error": str(e)}
                )

        return results

    def _process_single_document(self, file_key: str, filename: str):

        start_ms = int(time.time() * 1000)
        local_path = os.path.join("temp", filename)

        if not self.s3.download_file(file_key, local_path):

            return {
                "file": filename,
                "status": "download_failed",
                "file_hash": None,
                "destination": None,
                "confidence": 0,
            }

        try:
            file_hash = self.hashing.generate_file_hash(local_path)
        except Exception:
            file_hash = None

        if file_hash and self.csv_service.document_hash_exists(file_hash):

            self.s3.move_file(file_key, f"raw/documents/duplicate/{filename}")

            return {
                "file": filename,
                "status": "duplicate_skipped",
                "file_hash": file_hash,
                "destination": f"raw/documents/duplicate/{filename}",
                "confidence": 0,
            }

        raw_text, _ = self.extractor.extract_text(local_path)

        if len(raw_text.strip()) < 50:

            self.s3.move_file(file_key, f"raw/failed/{filename}")

            return {
                "file": filename,
                "status": "invalid_text",
                "file_hash": file_hash,
                "destination": f"raw/failed/{filename}",
                "confidence": 0,
            }

        clean_text = self.cleaner.clean(raw_text)

        normalized_output = normalize_text(clean_text)

        classification_text = normalized_output["normalized_for_classification"]

        classification = self.classifier.classify_document(
            classification_text, filename
        )

        domain = classification.get("domain", "OTHER").lower()
        sub_domain = classification.get("sub_domain", "OTHER").lower()
        classification_confidence = float(classification.get("confidence", 0))

        print(
            f"Classification Result: domain={domain} sub_domain={sub_domain} confidence={classification_confidence}"
        )

        # ---------------------------------------------------------
        # IMPORTANT: STOP processing if classified as OTHER
        # ---------------------------------------------------------

        if domain == "other" or sub_domain == "other":

            print(f"Skipping non-tax document → {filename}")

            self.s3.move_file(file_key, f"review/{filename}")

            duration_ms = int(time.time() * 1000) - start_ms

            self.logger.log_processed_file(
                filename=filename,
                file_hash=file_hash if file_hash else "unknown",
                domain=domain,
                sub_domain=sub_domain,
                confidence=int(classification_confidence),
                processing_status="SKIPPED_OTHER",
                duration_ms=duration_ms,
            )

            return {
                "file": filename,
                "status": "skipped_other",
                "file_hash": file_hash,
                "destination": f"review/{filename}",
                "confidence": int(classification_confidence),
            }

        validation_confidence = self.validation.adjust_confidence(
            domain, sub_domain, classification_confidence, clean_text
        )

        pii_result = self.pii_service.redact(clean_text)
        clean_text = pii_result["clean_text"]

        if not file_hash:
            file_hash = self.hashing.generate_hash(clean_text)

        if self.csv_service.document_hash_exists(file_hash):

            self.s3.move_file(file_key, f"raw/documents/duplicate/{filename}")

            return {
                "file": filename,
                "status": "duplicate_skipped",
                "file_hash": file_hash,
                "destination": f"raw/documents/duplicate/{filename}",
                "confidence": int(validation_confidence),
            }

        threshold = settings.CONFIDENCE_THRESHOLD

        processing_status = (
            "AUTO_APPROVED" if int(validation_confidence) >= threshold else "REVIEW"
        )

        structured_json = json_builder.build_document_structured(
            domain=domain,
            sub_domain=sub_domain,
            clean_text=clean_text,
            filename=filename,
            file_hash=file_hash,
            classification_confidence=int(classification_confidence),
            validation_adjusted_confidence=int(validation_confidence),
            processing_status=processing_status,
            entities_removed=len(pii_result["redaction_log"]),
        )

        record = json_builder.build_document_csv_record(structured_json)

        self.csv_service.append_documents(record)

        target_path = (
            f"processed/{domain}/{sub_domain}/{filename}"
            if processing_status == "AUTO_APPROVED"
            else f"review/{filename}"
        )

        self.s3.move_file(file_key, target_path)

        duration_ms = int(time.time() * 1000) - start_ms

        self.logger.log_processed_file(
            filename=filename,
            file_hash=file_hash,
            domain=domain,
            sub_domain=sub_domain,
            confidence=int(validation_confidence),
            processing_status=processing_status,
            duration_ms=duration_ms,
        )

        return {
            "file": filename,
            "status": "document_processed",
            "file_hash": file_hash,
            "destination": target_path,
            "confidence": int(validation_confidence),
            "processing_status": processing_status,
        }

    # ---------------------------------------------------------
    # BOOK PROCESSING
    # ---------------------------------------------------------

    def process_books(self, session_id: str = None):

        prefix = f"raw/books/{session_id}/" if session_id else "raw/books/"
        files = self.s3.list_files(prefix)

        results = []

        for file_key in tqdm(files, desc="Books", unit="file"):

            if file_key.endswith("/") or "/duplicate/" in file_key:
                continue

            filename = os.path.basename(file_key)

            result = self._process_single_book(file_key, filename)

            results.append(result)

        return results

    def _process_single_book(self, file_key: str, filename: str):

        local_path = os.path.join("temp", filename)

        if not self.s3.download_file(file_key, local_path):

            return {"file": filename, "status": "download_failed"}

        text, _ = self.extractor.extract_text(local_path)

        if len(text.strip()) < 50:

            self.s3.move_file(file_key, f"raw/failed/{filename}")

            return {"file": filename, "status": "invalid_text"}

        clean_text = self.cleaner.clean(text)
        cleaned_text = self._clean_book_text(clean_text)

        file_hash = self.hashing.generate_hash(cleaned_text)

        if self.csv_service.book_hash_exists(file_hash):

            self.s3.move_file(file_key, f"raw/books/duplicate/{filename}")

            return {"file": filename, "status": "duplicate_skipped"}

        chunks = [cleaned_text[i:i + 30000] for i in range(0, len(cleaned_text), 30000)]

        structured_output = []

        for idx, chunk in enumerate(chunks, start=1):

            structured_output.append(
                json_builder.build_book_chunk_record(
                    text_chunk=chunk,
                    filename=filename,
                    file_hash=file_hash,
                    chunk_number=idx,
                    total_chunks=len(chunks),
                )
            )

        self.csv_service.append_books(structured_output)

        self.s3.move_file(file_key, f"processed/{filename}")

        return {
            "file": filename,
            "status": "book_processed",
            "file_hash": file_hash,
            "destination": f"processed/{filename}",
            "chunks_created": len(chunks),
        }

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
    # LOCK-AWARE WRAPPERS
    # ---------------------------------------------------------

    def _run_full_pipeline_with_lock(self, session_id: str, lock):
        try:
            self.run_full_pipeline(session_id=session_id)
        finally:
            lock.release()

    def _run_doc_pipeline_with_lock(self, session_id: str, lock):
        try:
            self._reset_state()
            self.process_documents(session_id=session_id)
            self._finalize_state()
        finally:
            lock.release()

    def _run_book_pipeline_with_lock(self, session_id: str, lock):
        try:
            self._reset_state()
            self.process_books(session_id=session_id)
            self._finalize_state()
        finally:
            lock.release()

    def _run_pipeline_with_lock_release(self, lock):
        try:
            self.run_full_pipeline()
        finally:
            lock.release()