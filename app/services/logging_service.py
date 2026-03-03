"""
Production-grade structured logging for the tax document processing pipeline.

Writes JSON-lines formatted logs to support downstream analytics, auditing, and debugging.
Each log entry captures full processing metadata including timings, errors, and file hashes.
"""

import json
import os
from datetime import datetime
from typing import Optional, Dict, Any


class LoggingService:
    """Manages structured JSON logging for processing pipeline."""

    def __init__(self, log_file: str = "logs/processing.log"):
        self.log_file = log_file
        os.makedirs(os.path.dirname(log_file), exist_ok=True)

    def log_processed_file(
        self,
        filename: str,
        file_hash: str,
        domain: str,
        sub_domain: str,
        confidence: int,
        processing_status: str,
        duration_ms: int,
        error: Optional[str] = None,
        additional_fields: Optional[Dict[str, Any]] = None,
    ):
        """
        Log a successfully or unsuccessfully processed file.

        All fields are captured in JSON lines format for easy parsing and analysis.
        """
        entry = {
            "filename": filename,
            "file_hash": file_hash,
            "domain": domain,
            "sub_domain": sub_domain,
            "confidence": confidence,
            "processing_status": processing_status,
            "duration_ms": duration_ms,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "error": error,
        }

        if additional_fields:
            entry.update(additional_fields)

        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            print(f"Logging error for {filename}: {e}")

    def log_book_chunk(
        self,
        filename: str,
        file_hash: str,
        chunk_number: int,
        total_chunks: int,
        duration_ms: int,
        error: Optional[str] = None,
    ):
        """Log processing of a book chunk."""
        entry = {
            "filename": filename,
            "file_hash": file_hash,
            "type": "BOOK",
            "domain": "BOOK",
            "sub_domain": "GENERAL",
            "chunk_number": chunk_number,
            "total_chunks": total_chunks,
            "duration_ms": duration_ms,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "error": error,
        }

        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            print(f"Logging error for {filename}: {e}")
