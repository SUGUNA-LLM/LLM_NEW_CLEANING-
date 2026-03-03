"""
Production-grade document and book processing pipeline with state tracking.

Orchestrates the full flow:
  - File discovery and sorting
  - Text extraction and normalization
  - Classification + validation
  - PII redaction
  - Duplicate detection
  - CSV persistence
  - Comprehensive logging

Supports background execution with in-memory state for real-time status queries.
"""

import os
import time
from datetime import datetime
from enum import Enum
from typing import Optional, List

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
from app.services import json_builder
from app.config import settings


SUPPORTED_EXTENSIONS = [".pdf", ".txt", ".json", ".docx"]


class ProcessingState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    COMPLETED = "completed"
    ERROR = "error"


class ProcessingService:
    """Orchestrates the tax document processing pipeline."""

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

        os.makedirs("temp", exist_ok=True)
        os.makedirs("output", exist_ok=True)
        os.makedirs("logs", exist_ok=True)

        # ===== IN-MEMORY STATE TRACKING =====
        self.is_processing = False
        self.current_state = ProcessingState.IDLE
        self.current_stage: Optional[str] = None
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
        self.error: Optional[str] = None

        # statistics
        self.stats = {
            "processed": 0,
            "review": 0,
            "duplicates": 0,
            "failed": 0,
            "total": 0,
        }

    def get_status(self) -> dict:
        """Return current processing status for /status endpoint."""
        return {
            "is_processing": self.is_processing,
            "current_state": self.current_state.value,
            "current_stage": self.current_stage,
            "last_run": self.start_time.isoformat() + "Z" if self.start_time else None,
            "stats": self.stats.copy(),
            "error": self.error,
        }

    def _reset_state(self):
        """Reset runtime state for a new processing run."""
        self.is_processing = True
        self.current_state = ProcessingState.RUNNING
        self.current_stage = None
        self.start_time = datetime.utcnow()
        self.end_time = None
        self.error = None
        self.stats = {
            "processed": 0,
            "review": 0,
            "duplicates": 0,
            "failed": 0,
            "total": 0,
        }

    def _finalize_state(self, error=None):
        """Mark processing complete or errored."""
        self.end_time = datetime.utcnow()
        self.is_processing = False
        self.current_stage = None  # CRITICAL FIX: Clear stage to stop UI infinite loops
        if error:
            self.current_state = ProcessingState.ERROR
            self.error = error
        else:
            self.current_state = ProcessingState.COMPLETED
            self.error = None

    # ==========================================================
    # STAGE 0 → STAGE 2: DOCUMENT/BOOK TRIAGE
    # ==========================================================
    def process_unprocessed_files(self) -> list:
        """Scan raw/unprocessed/ and sort into documents/ or books.

        Provides progress output to console using tqdm and simple prints.
        """
        prefix = "raw/unprocessed/"
        files = self.s3.list_files(prefix)
        results = []

        print(f"Scanning {len(files)} items in {prefix}")
        for file_key in tqdm(files, desc="Segregating files", unit="file"):
            if file_key.endswith("/"):
                continue

            filename = os.path.basename(file_key)
            extension = os.path.splitext(filename)[1].lower()

            # Unsupported extension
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

            # BOOK DETECTION
            is_book = self._is_book(text, page_count)

            if is_book:
                self.s3.move_file(file_key, f"raw/books/{filename}")
                results.append({"file": filename, "status": "moved_to_books"})
                print(f"Moved {filename} → raw/books/")
            else:
                self.s3.move_file(file_key, f"raw/documents/{filename}")
            results.append({"file": filename, "status": "moved_to_documents"})
            print(f"Moved {filename} → raw/documents/")

        # Initialize total files for stats
        self.stats["total"] = len([r for r in results if r["status"] in ["moved_to_documents", "moved_to_books"]])
        return results

    def _is_book(self, text: str, page_count: int) -> bool:
        """Strict book detection logic.

        Previous implementation treated any file with more than 80 pages or
        a handful of keywords + length > 5k as a book.  That was far too
        aggressive and caused ordinary documents to be routed to
        ``raw/books/``.  To avoid misclassification we now require **all** of
        the following:

        1. page_count >= 120
        2. text length >= 20,000 characters
        3. at least two of the defined book indicators appear in the text

        Debug logging is printed so operations can be audited and the
        routing decision observed in logs.
        """
        # prepare lowercase once for efficiency
        lowered = text.lower()

        indicators = [
            "chapter",
            "table of contents",
            "isbn",
            "edition",
            "preface",
            "index",
        ]

        found = sum(1 for kw in indicators if kw in lowered)

        # debug output for troubleshooting and verification
        print(f"[BOOK CHECK] pages={page_count}, length={len(text)}, indicators={found} ({', '.join([kw for kw in indicators if kw in lowered])})")

        # strict gating
        if page_count >= 120 and len(text) >= 20000 and found >= 2:
            return True

        return False

    # ==========================================================
    # FULL PIPELINE ORCHESTRATION
    # ==========================================================
    def run_full_pipeline(self):
        """
        Execute complete pipeline: unprocessed → documents + books.

        Called from /process endpoint via BackgroundTasks.
        Sets up state tracking and error handling.
        """
        self._reset_state()
        try:
            print("\n========================================")
            print("TAX AI PIPELINE STARTED")
            print("========================================\n")

            # Stage 0
            self.current_stage = "Scanning unprocessed folder"
            print("Scanning unprocessed folder...")
            unprocessed_results = self.process_unprocessed_files()
            total_files = len(unprocessed_results)
            docs = sum(1 for r in unprocessed_results if r.get("status") == "moved_to_documents")
            books = sum(1 for r in unprocessed_results if r.get("status") == "moved_to_books")
            others = sum(1 for r in unprocessed_results if r.get("status") == "moved_to_others")
            print(f"Found {total_files} files in raw/unprocessed/\n")
            print(f"Moved {docs} to documents.")
            print(f"Moved {books} to books.")
            if others:
                print(f"Moved {others} to others.\n")

            # Stage 1: Documents
            self.current_stage = "Processing documents"
            print("\nStarting document processing...\n")
            self.process_documents()

            # Stage 2: Books
            self.current_stage = "Processing books"
            print("\nStarting book processing...\n")
            self.process_books()

            self._finalize_state()

            # show summary
            print("\n========================================")
            print("PIPELINE COMPLETED")
            print(
                f"Processed: {self.stats['processed']}\n"
                f"Review: {self.stats['review']}\n"
                f"Duplicates: {self.stats['duplicates']}\n"
                f"Failed: {self.stats['failed']}"
            )
            print("========================================\n")
        except Exception as e:
            self._finalize_state(error=str(e))
            raise

    # ==========================================================
    # DOCUMENT PIPELINE
    # ==========================================================
    def process_documents(self) -> list:
        """
        Process all documents in raw/documents/.

        Flow:
          Download → Extract → Normalize → Classify → Validate
          → PII Redact → Duplicate Check → Build JSON → CSV Append
          → Move File → Log
        """
        prefix = "raw/documents/"
        files = self.s3.list_files(prefix)
        results = []

        print(f"Processing {len(files)} documents...")
        self.stats["total"] = len(files)
        pbar = tqdm(files, desc="Documents", unit="file")
        for file_key in pbar:
            if file_key.endswith("/") or "/duplicate/" in file_key:
                continue

            filename = os.path.basename(file_key)
            pbar.set_postfix_str(f"File={filename}")
            start_ms = int(time.time() * 1000)

            try:
                result = self._process_single_document(file_key, filename)
                results.append(result)

                # update stats
                if result["status"] == "duplicate_skipped":
                    self.stats["duplicates"] += 1
                elif result["status"] == "document_processed":
                    status = result.get("processing_status")
                    if status == "AUTO_APPROVED":
                        self.stats["processed"] += 1
                    else:
                        self.stats["review"] += 1
                elif result["status"] in ["download_failed", "invalid_text"]:
                    self.stats["failed"] += 1

            except Exception as e:
                self.stats["failed"] += 1
                results.append({"file": filename, "status": "error", "error": str(e)})

                duration_ms = int(time.time() * 1000) - start_ms
                self.logger.log_processed_file(
                    filename=filename,
                    file_hash="unknown",
                    domain="OTHER",
                    sub_domain="OTHER",
                    confidence=0,
                    processing_status="FAILED",
                    duration_ms=duration_ms,
                    error=str(e),
                )

        return results

    def _process_single_document(self, file_key: str, filename: str) -> dict:
        """Process a single document file (internal)."""
        start_ms = int(time.time() * 1000)
        local_path = os.path.join("temp", filename)

        # ① Download
        self.current_stage = f"Downloading {filename}"
        print(f"[10%] Downloading {filename}")
        if not self.s3.download_file(file_key, local_path):
            return {"file": filename, "status": "download_failed"}

        # ② Extract
        self.current_stage = f"Extracting {filename}"
        print(f"[20%] Extracting text from {filename}")
        raw_text, _ = self.extractor.extract_text(local_path)

        if len(raw_text.strip()) < 50:
            self.s3.move_file(file_key, f"raw/failed/{filename}")
            return {"file": filename, "status": "invalid_text"}

        # ③ Clean & Normalize
        self.current_stage = f"Cleaning {filename}"
        print(f"[30%] Cleaning and normalizing text for {filename}")
        
        # Part 2: Clean unwanted symbols BEFORE Classification, PII, Hashing, CSV storage
        clean_text = self.cleaner.clean(raw_text)
        
        normalized_output = normalize_text(clean_text)
        # We use clean_text from cleaner for storage/PII/Hashing
        classification_text = normalized_output["normalized_for_classification"]

        # ④ Classify
        self.current_stage = f"Classifying {filename}"
        print(f"[40%] Classifying {filename}")
        classification = self.classifier.classify_document(
            classification_text, filename
        )

        domain = classification.get("domain", "OTHER").lower()
        sub_domain = classification.get("sub_domain", "OTHER").lower()
        classification_confidence = float(classification.get("confidence", 0))

        if classification_confidence <= 1:
            classification_confidence *= 100

        # ⑤ Validate (adjust confidence based on guardrails)
        print(f"[50%] Validating {filename}")
        validation_adjusted_confidence = self.validation.adjust_confidence(
            domain, sub_domain, classification_confidence, clean_text
        )

        # ⑥ PII Redact
        self.current_stage = f"Redacting PII in {filename}"
        print(f"[60%] Redacting PII in {filename}")
        pii_result = self.pii_service.redact(clean_text)
        clean_text = pii_result.get("clean_text", clean_text)
        redaction_log = pii_result.get("redaction_log", [])

        # ⑦ Hash (after redaction)
        self.current_stage = f"Hashing {filename}"
        print(f"[70%] Hashing {filename}")
        file_hash = self.hashing.generate_hash(clean_text)

        # ⑧ Duplicate Check
        self.current_stage = f"Checking duplicates for {filename}"
        print(f"[80%] Checking duplicates for {filename}")
        if self.csv_service.document_hash_exists(file_hash):
            self.s3.move_file(file_key, f"raw/documents/duplicate/{filename}")

            duration_ms = int(time.time() * 1000) - start_ms
            self.logger.log_processed_file(
                filename=filename,
                file_hash=file_hash,
                domain=domain,
                sub_domain=sub_domain,
                confidence=int(classification_confidence),
                processing_status="DUPLICATE",
                duration_ms=duration_ms,
            )

            return {"file": filename, "status": "duplicate_skipped"}

        # ⑨ Confidence Gate + Processing Status
        threshold = settings.CONFIDENCE_THRESHOLD

        if validation_adjusted_confidence >= threshold and domain != "other":
            processing_status = "AUTO_APPROVED"
        else:
            processing_status = "REVIEW"

        # ⑩ Build Structured JSON
        self.current_stage = f"Building record for {filename}"
        print(f"[90%] Building record for {filename}")
        structured_json = json_builder.build_document_structured(
            domain=domain,
            sub_domain=sub_domain,
            clean_text=clean_text,
            filename=filename,
            file_hash=file_hash,
            classification_confidence=int(classification_confidence),
            validation_adjusted_confidence=int(validation_adjusted_confidence),
            processing_status=processing_status,
            entities_removed=len(redaction_log),
        )

        record = json_builder.build_document_csv_record(structured_json)

        # ⑪ Atomic CSV Append
        self.current_stage = f"Appending CSV for {filename}"
        self.csv_service.append_documents(record)

        # ⑫ Route & Move (GUARD: prevent moving already-moved files)
        self.current_stage = f"Moving {filename} to destination"
        print(f"[100%] Moving {filename} to destination")
        
        # GUARD: Prevent attempting to move a file that's already been moved
        # This prevents duplicate processing and infinite loops
        try:
            source_files = self.s3.list_files(os.path.dirname(file_key) + "/")
            source_exists = any(f == file_key for f in source_files)
            if not source_exists:
                print(f"[MOVE] Skipping {filename}: already moved to destination")
                return {
                    "file": filename,
                    "status": "already_moved",
                }
        except Exception as e:
            print(f"[MOVE] Warning: could not verify if {filename} exists: {e}")
            # Continue with move anyway if we can't verify
        
        if validation_adjusted_confidence >= threshold and domain != "other":
            target_path = f"processed/{domain}/{sub_domain}/{filename}"
        else:
            target_path = f"review/{filename}"

        self.s3.move_file(file_key, target_path)
        print(f"[MOVE] Successfully moved {filename} → {target_path}")

        # ⑬ Log
        duration_ms = int(time.time() * 1000) - start_ms
        self.logger.log_processed_file(
            filename=filename,
            file_hash=file_hash,
            domain=domain,
            sub_domain=sub_domain,
            confidence=int(validation_adjusted_confidence),
            processing_status=processing_status,
            duration_ms=duration_ms,
            additional_fields={"entities_removed": len(redaction_log)},
        )

        return {
            "file": filename,
            "status": "document_processed",
            "destination": target_path,
            "processing_status": processing_status,
        }

    # ==========================================================
    # BOOK PIPELINE
    # ==========================================================
    def process_books(self) -> list:
        """
        Process all books in raw/books/.

        Flow:
          Download → Extract → Clean Headers/Footers → Chunk
          → Build JSON per chunk → CSV Append → Move File → Log
        """
        prefix = "raw/books/"
        files = self.s3.list_files(prefix)
        results = []

        print(f"Processing {len(files)} books...")
        self.stats["total"] = len(files)
        pbar = tqdm(files, desc="Books", unit="file")
        for file_key in pbar:
            if file_key.endswith("/") or "/duplicate/" in file_key:
                continue

            filename = os.path.basename(file_key)
            pbar.set_postfix_str(f"File={filename}")
            start_ms = int(time.time() * 1000)

            try:
                result = self._process_single_book(file_key, filename)
                results.append(result)
                
                if result["status"] == "book_processed":
                    self.stats["processed"] += 1
                elif result["status"] == "duplicate_skipped":
                    self.stats["duplicates"] += 1
                else:
                    self.stats["failed"] += 1

            except Exception as e:
                self.stats["failed"] += 1
                results.append({"file": filename, "status": "error", "error": str(e)})

                duration_ms = int(time.time() * 1000) - start_ms
                self.logger.log_book_chunk(
                    filename=filename,
                    file_hash="unknown",
                    chunk_number=0,
                    total_chunks=0,
                    duration_ms=duration_ms,
                    error=str(e),
                )

        return results

    def _process_single_book(self, file_key: str, filename: str) -> dict:
        """Process a single book file (internal)."""
        start_ms = int(time.time() * 1000)
        local_path = os.path.join("temp", filename)

        # ① Download
        self.current_stage = f"Downloading book {filename}"
        print(f"[10%] Downloading book {filename}")
        if not self.s3.download_file(file_key, local_path):
            return {"file": filename, "status": "download_failed"}

        # ② Extract
        self.current_stage = f"Extracting book {filename}"
        print(f"[20%] Extracting book text from {filename}")
        text, _ = self.extractor.extract_text(local_path)

        if len(text.strip()) < 50:
            self.s3.move_file(file_key, f"raw/failed/{filename}")
            return {"file": filename, "status": "invalid_text"}

        # ③ Clean book text
        self.current_stage = f"Cleaning book {filename}"
        print(f"[30%] Cleaning text for {filename}")
        
        # Deep cleaning first
        clean_text = self.cleaner.clean(text)
        
        # Then book specific header/footer cleaning
        cleaned_text = self._clean_book_text(clean_text)

        # ④ Hash
        self.current_stage = f"Hashing book {filename}"
        print(f"[40%] Calculating full file hash for {filename}")
        full_file_hash = self.hashing.generate_hash(cleaned_text)

        # ⑤ Duplicate Check
        self.current_stage = f"Checking book duplicates for {filename}"
        print(f"[50%] Checking book duplicates for {filename}")
        if self.csv_service.book_hash_exists(full_file_hash):
            self.s3.move_file(file_key, f"raw/books/duplicate/{filename}")

            duration_ms = int(time.time() * 1000) - start_ms
            self.logger.log_book_chunk(
                filename=filename,
                file_hash=full_file_hash,
                chunk_number=0,
                total_chunks=0,
                duration_ms=duration_ms,
            )

            return {"file": filename, "status": "duplicate_skipped"}

        # ⑥ Chunk (25k–30k characters)
        chunks = [
            cleaned_text[i : i + 30000] for i in range(0, len(cleaned_text), 30000)
        ]

        structured_output = []
        total_chunks = len(chunks)

        for index, chunk in enumerate(chunks, start=1):
            print(f"Creating chunk {index}/{total_chunks} for {filename}")
            structured_output.append(
                json_builder.build_book_chunk_record(
                    text_chunk=chunk,
                    filename=filename,
                    file_hash=full_file_hash,
                    chunk_number=index,
                    total_chunks=total_chunks,
                )
            )

        # ⑦ Atomic CSV Append
        self.current_stage = f"Appending book CSV for {filename}"
        print(f"[80%] Appending book chunks CSV for {filename}")
        self.csv_service.append_books(structured_output)

        # ⑧ Route & Move
        self.current_stage = f"Moving book {filename}"
        print(f"[90%] Moving processed book {filename}")
        self.s3.move_file(file_key, f"processed/{filename}")

        # ⑨ Log
        duration_ms = int(time.time() * 1000) - start_ms
        self.logger.log_book_chunk(
            filename=filename,
            file_hash=full_file_hash,
            chunk_number=total_chunks,
            total_chunks=total_chunks,
            duration_ms=duration_ms,
        )

        return {
            "file": filename,
            "status": "book_processed",
            "chunks_created": total_chunks,
        }

    # ==========================================================
    # UTILITY: BOOK TEXT CLEANING
    # ==========================================================
    def _clean_book_text(self, text: str) -> str:
        """Remove headers, footers, and junk lines from book text."""
        lines = text.split("\n")
        cleaned = []

        for line in lines:
            line = line.strip()

            # Skip pure page numbers
            if line.isdigit():
                continue

            # Skip very short lines (likely headers/footers)
            if len(line) < 3:
                continue

            cleaned.append(line)

        return "\n".join(cleaned)
