# app/services/csv_service.py
"""
Atomic CSV handling with S3 integration.

Production features
- Atomic writes
- FileLock concurrency protection
- Batch append support
- O(1) duplicate detection
- Buffered fsync writes
"""

import csv
import os
import shutil
import tempfile
from filelock import FileLock

from app.services.s3_service import S3Service


class CSVService:
    """Handles CSV persistence for documents and books."""

    def __init__(self, base_dir: str = "output"):
        self.base_dir = base_dir

        # Local paths
        self.documents_csv = os.path.join(base_dir, "master_documents.csv")
        self.books_csv = os.path.join(base_dir, "master_books.csv")

        # S3 paths (force forward slash)
        self.s3_documents_csv = f"{base_dir}/master_documents.csv"
        self.s3_books_csv = f"{base_dir}/master_books.csv"

        self.s3 = S3Service()

    # ==========================================================
    # HASH LOADING (O(1) DUPLICATE DETECTION)
    # ==========================================================

    def _load_hashes(self, csv_path):
        hashes = set()

        if not os.path.exists(csv_path):
            return hashes

        try:
            with open(csv_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if row.get("file_hash"):
                        hashes.add(row["file_hash"])
        except Exception:
            pass

        return hashes

    def document_hash_exists(self, file_hash):
        return file_hash in self._load_hashes(self.documents_csv)

    def book_hash_exists(self, file_hash):
        return file_hash in self._load_hashes(self.books_csv)

    # ==========================================================
    # S3 HELPERS
    # ==========================================================

    def _sync_csv_from_s3(self, local_path, s3_path):
        """Download CSV from S3 if local copy does not exist."""
        if os.path.exists(local_path):
            return
        try:
            self.s3.download_file(s3_path, local_path)
        except Exception:
            pass

    def _upload_csv_to_s3(self, local_path, s3_path):
        """Upload updated CSV back to S3."""
        if os.path.exists(local_path):
            try:
                self.s3.upload_file(local_path, s3_path)
            except Exception:
                pass

    # ==========================================================
    # GENERIC ATOMIC APPEND
    # ==========================================================

    def _atomic_append(self, csv_path, s3_path, records, fieldnames):
        if not records:
            return True

        lock = FileLock(csv_path + ".lock")

        with lock:

            # sync latest file
            self._sync_csv_from_s3(csv_path, s3_path)

            fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(csv_path) or ".")
            os.close(fd)

            try:
                file_exists = os.path.isfile(csv_path) and os.path.getsize(csv_path) > 0

                # copy existing
                if file_exists:
                    with open(csv_path, "r", encoding="utf-8") as src, \
                         open(tmp_path, "w", newline="", encoding="utf-8") as dst:
                        shutil.copyfileobj(src, dst)

                # append new rows
                with open(tmp_path, "a", newline="", encoding="utf-8") as csvfile:

                    if not file_exists:
                        csvfile.write(",".join(fieldnames) + "\n")

                    writer = csv.DictWriter(
                        csvfile,
                        fieldnames=fieldnames,
                        quoting=csv.QUOTE_MINIMAL,
                        extrasaction="ignore",
                    )

                    for r in records:
                        writer.writerow(r)

                    csvfile.flush()

                    try:
                        os.fsync(csvfile.fileno())
                    except Exception:
                        pass

                os.replace(tmp_path, csv_path)

            finally:
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except Exception:
                        pass

            self._upload_csv_to_s3(csv_path, s3_path)

        return True

    # ==========================================================
    # DOCUMENT CSV
    # ==========================================================

    def append_documents(self, records):

        if isinstance(records, dict):
            records = [records]

        fieldnames = [
            "domain",
            "sub_domain",
            "clean_text",
            "original_filename",
            "file_hash",
            "classification_confidence",
            "processing_status",
            "processed_timestamp",
        ]

        return self._atomic_append(
            self.documents_csv,
            self.s3_documents_csv,
            records,
            fieldnames,
        )

    # ==========================================================
    # BOOK CSV
    # ==========================================================

    def append_books(self, records):

        if isinstance(records, dict):
            records = [records]

        fieldnames = [
            "type",
            "domain",
            "sub_domain",
            "text",
            "original_filename",
            "file_hash",
            "chunk_number",
            "total_chunks",
            "processed_timestamp",
        ]

        return self._atomic_append(
            self.books_csv,
            self.s3_books_csv,
            records,
            fieldnames,
        )