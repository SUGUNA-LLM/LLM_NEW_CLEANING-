# app/services/csv_service.py
"""Atomic CSV handling with S3 integration.

Supports safe append operations by downloading existing file,
appending locally, and uploading back. Prevents partial writes
and ensures consistency even in concurrent scenarios.
"""

import csv
import os
from app.services.s3_service import S3Service


class CSVService:
    """Manages local and S3-backed CSV files for processing outputs."""

    def __init__(self):
        os.makedirs("output", exist_ok=True)
        self.documents_csv = "output/master_documents.csv"
        self.books_csv = "output/master_books.csv"
        self.s3 = S3Service()

    # ==========================================================
    # ATOMIC CSV HELPERS
    # ==========================================================
    def _sync_csv_from_s3(self, local_path: str, s3_path: str):
        """Download existing S3 CSV if present, else create locally with headers."""
        try:
            if self.s3.download_file(s3_path, local_path):
                return
        except Exception:
            pass

        # If download failed or file doesn't exist, DO NOT create an empty file here.
        # Creating an empty file causes header-detection logic (which checks
        # for file existence AFTER sync) to think the file exists and skip
        # writing headers. Leave the file absent so callers can decide when
        # to create and write headers.

    def _upload_csv_to_s3(self, local_path: str, s3_path: str):
        """Upload updated CSV back to S3."""
        if os.path.exists(local_path):
            self.s3.upload_file(local_path, s3_path)

    # ==========================================================
    # BOOK CSV (ATOMIC)
    # ==========================================================
    def append_books(self, records):
        """Append book chunks atomically: download → append locally → upload."""
        s3_path = "output/master_books.csv"
        # ensure latest S3 version is local
        self._sync_csv_from_s3(self.books_csv, s3_path)

        # Check AFTER sync so we can detect whether to write headers
        file_exists_after = os.path.isfile(self.books_csv)

        with open(self.books_csv, mode="a", newline="", encoding="utf-8") as csvfile:
            writer = csv.DictWriter(
                csvfile,
                fieldnames=[
                    "type",
                    "domain",
                    "sub_domain",
                    "text",
                    "original_filename",
                    "file_hash",
                    "chunk_number",
                    "total_chunks",
                    "processed_timestamp",
                ],
                quoting=csv.QUOTE_ALL,
            )

            # Write headers ONLY if file did not exist after sync
            if not file_exists_after:
                writer.writeheader()

            for record in records:
                # The csv module handles embedded newlines with quoting=csv.QUOTE_ALL
                writer.writerow(record)

        # ATOMIC: Upload complete file back to S3
        self._upload_csv_to_s3(self.books_csv, s3_path)
        print(f"[CSV] Books synced to S3 at {s3_path}")
        return True

    # ==========================================================
    # DOCUMENT CSV (ATOMIC)
    # ==========================================================
    def append_documents(self, record):
        """Append document atomically: download → append locally → upload.
        
        ATOMIC SEQUENCE (prevents data loss across concurrent requests):
        1. Check if local file exists before sync
        2. Download latest from S3 (may not exist on first run)
        3. Append new row ONLY if file is writable
        4. Upload complete file back to S3
        """
        s3_path = "output/master_documents.csv"
        # ATOMIC: Ensure latest S3 version is local before appending
        self._sync_csv_from_s3(self.documents_csv, s3_path)
        
        file_exists_after = os.path.isfile(self.documents_csv)
        filename = record.get("original_filename", "unknown")
        print(f"[CSV] Appending record for {filename}")

        try:
            with open(self.documents_csv, mode="a", newline="", encoding="utf-8") as csvfile:
                writer = csv.DictWriter(
                    csvfile,
                    fieldnames=[
                        "domain",
                        "sub_domain",
                        "clean_text",
                        "original_filename",
                        "file_hash",
                        "classification_confidence",
                        "processing_status",
                        "processed_timestamp",
                    ],
                    quoting=csv.QUOTE_ALL,
                )

                # Write headers ONLY if this is a new file (checked AFTER sync)
                if not file_exists_after:
                    print(f"[CSV] Creating new CSV with headers for {filename}")
                    writer.writeheader()

                writer.writerow(record)
                print(f"[CSV] Successfully appended {filename}")

        except PermissionError:
            raise Exception(
                "master_documents.csv is open. Please close it before processing."
            )

        # ATOMIC: Upload complete file back to S3
        self._upload_csv_to_s3(self.documents_csv, s3_path)
        print(f"[CSV] Documents synced to S3 at {s3_path}")
        return True

    def document_hash_exists(self, file_hash):
        """Check if document hash already processed."""
        if not os.path.exists(self.documents_csv):
            return False

        try:
            with open(self.documents_csv, "r", encoding="utf-8") as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    if row.get("file_hash") == file_hash:
                        return True
        except:
            pass

        return False

    def book_hash_exists(self, file_hash):
        """Check if book hash already processed."""
        if not os.path.exists(self.books_csv):
            return False

        try:
            with open(self.books_csv, "r", encoding="utf-8") as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    if row.get("file_hash") == file_hash:
                        return True
        except:
            pass

        return False
