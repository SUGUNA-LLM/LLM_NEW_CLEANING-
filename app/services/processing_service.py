import os
import re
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
    ".xls", ".xlsx", ".csv",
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
        self.classifier = ClassificationService()
        self.csv_service = CSVService()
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
                    self._handle_file_failure(file_key, "triage_validation", msg)
                    results.append({"file": filename, "status": "failed_unsupported"})
                    processed_count += 1
                    pbar.set_description(f"Triage | Success: {success_count} Fail: {self.stats['failed']}")
                    continue

                # File size check
                file_size = self.s3.get_file_size(file_key)
                if file_size > settings.MAX_FILE_SIZE:
                    msg = f"File exceeds 500MB limit: {file_size} bytes"
                    self._handle_file_failure(file_key, "triage_validation", msg, subfolder="size_limit")
                    results.append({"file": filename, "status": "failed_size_limit"})
                    processed_count += 1
                    pbar.set_description(f"Triage | Success: {success_count} Fail: {self.stats['failed']}")
                    continue

                if not self.s3.download_file(file_key, local_path):
                    self._handle_file_failure(file_key, "triage_download", "S3 download failed")
                    results.append({"file": filename, "status": "download_failed"})
                    processed_count += 1
                    continue

                try:
                    text, page_count = self.extractor.extract_text(local_path)
                except Exception as e:
                    self._handle_file_failure(file_key, "triage_extraction", str(e))
                    results.append({"file": filename, "status": "extraction_failed", "error": str(e)})
                    processed_count += 1
                    continue
                if self._is_book(text, page_count, filename):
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
                self._handle_file_failure(file_key, "triage_structural", str(e))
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

            # Phase 1: Segregation
            self.current_stage = "Triage (Segregation)"
            self.process_unprocessed_files(session_id=session_id)

            # Recalculate totals based on what was successfully segregated
            doc_prefix = f"raw/documents/{session_id}/" if session_id else "raw/documents/"
            book_prefix = f"raw/books/{session_id}/" if session_id else "raw/books/"
            
            docs_to_process = [f for f in self.s3.list_files(doc_prefix) if not f.endswith("/") and "/duplicate/" not in f]
            books_to_process = [f for f in self.s3.list_files(book_prefix) if not f.endswith("/") and "/duplicate/" not in f]
            
            initial_count = len(docs_to_process) + len(books_to_process)
            self.stats["total"] = initial_count
            print(f"\n[PHASE] Analysis started. Total items: {initial_count}\n")

            # Phase 2: Documents
            if docs_to_process:
                self.current_stage = "Processing documents"
                self.process_documents(session_id=session_id)

            # Phase 3: Books
            if books_to_process:
                self.current_stage = "Processing books"
                self.process_books(session_id=session_id)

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
                result = self._process_single_document(file_key, filename)
                results.append(result)

                status = result.get("status")
                if status == "duplicate_skipped":
                    self.stats["duplicates"] += 1
                    DUPLICATES_SKIPPED.inc()
                    success_count += 1
                elif status == "document_processed":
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
                self._handle_file_failure(file_key, "document_processing_loop", str(e))
                results.append({"file": filename, "status": "error", "error": str(e)})
                processed_count += 1
                pbar.set_description(f"Documents | Success: {success_count} Fail: {self.stats['failed']}")

        print(f"Phase Documents Completed - Total: {total_to_process}, Processed: {processed_count} (Success: {success_count}, Fail: {self.stats['failed']})")
        if processed_count != total_to_process:
            self.logger.log_error(f"CRITICAL: Mismatch in document count! Expected {total_to_process}, Got {processed_count}")

        return results

    def _process_single_document(self, file_key: str, filename: str):
        """Strict 10-step sequential processing for a single document."""
        start_ts = time.time()
        start_ms = int(start_ts * 1000)
        local_path = os.path.join("temp", filename)
        file_hash = None

        def check_timeout():
            if time.time() - start_ts > settings.PROCESSING_TIMEOUT:
                raise TimeoutError("Processing timeout exceeded")

        try:
            # Step 1: Segregation (Logic already happened in process_unprocessed_files)
            is_legal_book = "raw/books/" in file_key or "/books/" in file_key
            
            # Step 2: Download & Download Verification
            check_timeout()
            if not self.s3.download_file(file_key, local_path):
                self._handle_file_failure(file_key, "download", "S3 download failed")
                return {"file": filename, "status": "failed_download"}

            # Step 3: Text Extraction
            check_timeout()
            try:
                raw_text, _ = self.extractor.extract_text(local_path)
            except Exception as e:
                self._handle_file_failure(file_key, "extraction", str(e))
                return {"file": filename, "status": "failed_extraction", "error": str(e)}

            if not raw_text or len(raw_text.strip()) == 0:
                self._handle_file_failure(file_key, "extraction", "Extraction failed: empty content")
                return {"file": filename, "status": "failed_extraction"}

            # Step 4: Text Cleaning
            check_timeout()
            clean_text = self.cleaner.clean(raw_text)

            # Step 5: Text Normalization
            check_timeout()
            normalized_output = normalize_text(clean_text)
            classification_text = normalized_output["normalized_for_classification"]

            # Step 6: Classification (Domain + Subdomain)
            check_timeout()
            force_type = "book" if is_legal_book else None
            classification = self.classifier.classify_document(classification_text, filename, force_type=force_type)
            domain = classification.get("domain", "OTHER").lower()
            sub_domain = classification.get("sub_domain", "OTHER").lower()
            classification_confidence = float(classification.get("confidence", 0))

            # Step 7: Confidence Validation
            # Initial domain check
            valid_domains = ["gst", "tds", "it", "roc"]
            if domain not in valid_domains:
                self._handle_file_failure(file_key, "validation", f"Invalid domain: {domain}")
                return {"file": filename, "status": "failed_invalid_domain"}

            # Adjusted confidence
            validation_confidence = self.validation.adjust_confidence(
                domain, sub_domain, classification_confidence, clean_text
            )

            # Step 8: PII Redaction (SKIP for Legal Books)
            check_timeout()
            if is_legal_book:
                self.logger.info("Processing as BOOK (forced) - Skipping PII redaction")
                final_clean_text = clean_text
            else:
                pii_result = self.pii_service.redact(clean_text)
                final_clean_text = pii_result["clean_text"]

            # Step 9: Hash Generation & Duplicate Detection (Early + Final)
            # Generate hash from cleaned content if needed
            check_timeout()
            file_hash = self.hashing.generate_hash(final_clean_text)

            if self.csv_service.document_hash_exists(file_hash):
                self.s3.move_file(file_key, f"raw/documents/duplicate/{filename}")
                self.logger.log_event("duplicate_detected", filename)
                return {
                    "file": filename,
                    "status": "duplicate_skipped",
                    "file_hash": file_hash,
                    "confidence": int(validation_confidence)
                }

            # Step 10: CSV Storage & Final Move
            check_timeout()
            threshold = settings.CONFIDENCE_THRESHOLD
            processing_status = "AUTO_APPROVED" if int(validation_confidence) >= threshold else "REVIEW"

            structured_json = json_builder.build_document_structured(
                domain=domain,
                sub_domain=sub_domain,
                clean_text=final_clean_text,
                filename=filename,
                file_hash=file_hash,
                classification_confidence=int(classification_confidence),
                validation_adjusted_confidence=int(validation_confidence),
                processing_status=processing_status,
                entities_removed=0 if is_legal_book else len(pii_result["redaction_log"]),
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

            self.logger.log_event("file_processing_completed", filename)

            return {
                "file": filename,
                "status": "document_processed",
                "file_hash": file_hash,
                "destination": target_path,
                "confidence": int(validation_confidence),
                "processing_status": processing_status,
            }

        except TimeoutError as e:
            self._handle_file_failure(file_key, "processing_timeout", str(e), subfolder="timeout")
            return {"file": filename, "status": "error_timeout", "error": str(e)}
        except Exception as e:
            self._handle_file_failure(file_key, "processing", str(e))
            return {"file": filename, "status": "error", "error": str(e)}
        finally:
            if os.path.exists(local_path):
                try:
                    os.remove(local_path)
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
                result = self._process_single_book(file_key, filename)
                results.append(result)

                status = result.get("status")
                if status == "book_processed":
                    self.stats["processed"] += 1
                    TOTAL_PROCESSED.inc()
                    success_count += 1
                elif status == "duplicate_skipped":
                    self.stats["duplicates"] += 1
                    DUPLICATES_SKIPPED.inc()
                    success_count += 1
                else:
                    # _process_single_book handles its own failures internally
                    pass
                
                processed_count += 1
                pbar.set_description(f"Books | Success: {success_count} Fail: {self.stats['failed']}")
            except Exception as e:
                self._handle_file_failure(file_key, "book_processing_loop", str(e))
                results.append({"file": filename, "status": "error", "error": str(e)})
                processed_count += 1
                pbar.set_description(f"Books | Success: {success_count} Fail: {self.stats['failed']}")

        print(f"Phase Books Completed - Total: {total_to_process}, Processed: {processed_count} (Success: {success_count}, Fail: {self.stats['failed']})")
        if processed_count != total_to_process:
            self.logger.log_error(f"CRITICAL: Mismatch in book count! Expected {total_to_process}, Got {processed_count}")

        return results

    def _process_single_book(self, file_key: str, filename: str):
        """Sequential processing for a single book."""
        start_ts = time.time()
        local_path = os.path.join("temp", filename)

        def check_timeout():
            if time.time() - start_ts > settings.PROCESSING_TIMEOUT:
                raise TimeoutError("Processing timeout exceeded")

        try:
            # Step 1: Segregation (Logic already happened in process_unprocessed_files)

            # Step 2: Download & Download Verification
            check_timeout()
            if not self.s3.download_file(file_key, local_path):
                self._handle_file_failure(file_key, "download", "S3 download failed")
                return {"file": filename, "status": "failed_download"}

            # Step 3: Text Extraction
            check_timeout()
            try:
                text, _ = self.extractor.extract_text(local_path)
            except Exception as e:
                self._handle_file_failure(file_key, "extraction", str(e))
                return {"file": filename, "status": "failed_extraction", "error": str(e)}

            if not text or len(text.strip()) == 0:
                self._handle_file_failure(file_key, "extraction", "Extraction failed: empty content")
                return {"file": filename, "status": "failed_extraction"}

            # Step 4: Text Cleaning
            check_timeout()
            clean_text = self.cleaner.clean(text)
            final_clean_text = self._clean_book_text(clean_text)

            # Step 5: Hash Generation & Duplicate Detection
            check_timeout()
            file_hash = self.hashing.generate_hash(final_clean_text)

            if self.csv_service.book_hash_exists(file_hash):
                self.s3.move_file(file_key, f"raw/books/duplicate/{filename}")
                self.logger.log_event("duplicate_detected", filename)
                return {"file": filename, "status": "duplicate_skipped", "file_hash": file_hash}

            # Step 6: Chunking (Token-based 1200/150)
            check_timeout()
            self.logger.info(f"Chunking with size={settings.CHUNK_SIZE}, overlap={settings.CHUNK_OVERLAP}")
            
            try:
                enc = tiktoken.get_encoding("cl100k_base")
                tokens = enc.encode(final_clean_text)
                
                chunks = []
                for i in range(0, len(tokens), settings.CHUNK_SIZE - settings.CHUNK_OVERLAP):
                    chunk_tokens = tokens[i : i + settings.CHUNK_SIZE]
                    chunks.append(enc.decode(chunk_tokens))
                    if i + settings.CHUNK_SIZE >= len(tokens):
                        break
                
                if not chunks:
                    chunks = [final_clean_text]
            except Exception as e:
                self.logger.warning(f"Tiktoken failed, falling back to character chunking: {e}")
                chunks = [final_clean_text[i:i + 30000] for i in range(0, len(final_clean_text), 30000)]

            # Step 7: Classification (on FIRST chunk only)
            check_timeout()
            first_chunk = chunks[0]
            # Normalize first chunk for classification
            normalized_chunk = normalize_text(first_chunk)["normalized_for_classification"]
            classification = self.classifier.classify_document(normalized_chunk, filename, force_type="book")
            domain = classification.get("domain", "OTHER").lower()
            sub_domain = classification.get("sub_domain", "OTHER").lower()

            # Step 8: CSV Storage
            check_timeout()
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
            
            # Move to processed folder with domain/sub_domain if needed, or just keep original path
            # The requirement says "Instead of clean_text: str Return clean_text, chunks, chunk_count"
            # But the existing logic moves to processed/{filename}. I'll stick to that but ensure domain is logged.
            self.s3.move_file(file_key, f"processed/{domain}/{sub_domain}/{filename}")

            self.logger.log_event("file_processing_completed", filename)

            return {
                "file": filename,
                "status": "book_processed",
                "clean_text": final_clean_text,
                "chunks": chunks,
                "chunk_count": len(chunks),
                "file_hash": file_hash,
                "domain": domain,
                "sub_domain": sub_domain,
                "destination": f"processed/{domain}/{sub_domain}/{filename}",
            }
        except TimeoutError as e:
            self._handle_file_failure(file_key, "processing_timeout", str(e), subfolder="timeout")
            return {"file": filename, "status": "error_timeout", "error": str(e)}
        except Exception as e:
            self._handle_file_failure(file_key, "processing", str(e))
            return {"file": filename, "status": "error", "error": str(e)}
        finally:
            if os.path.exists(local_path):
                try:
                    os.remove(local_path)
                except Exception:
                    pass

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

    def _handle_file_failure(self, file_key: str, stage: str, reason: str, subfolder: str = ""):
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