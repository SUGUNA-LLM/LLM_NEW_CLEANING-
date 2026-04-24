"""Metadata store for processed documents.

Uses PostgreSQL when ``DATABASE_URL`` is set (e.g. AWS RDS), otherwise SQLite via ``DB_PATH``.
"""

import os
import sqlite3
import threading
from datetime import datetime
from typing import Any, Optional

from app.config import settings

# SQLite allows only one writer at a time; parallel file processing uses threads.
_sqlite_write_lock = threading.Lock()


def _use_postgres() -> bool:
    return bool(settings.DATABASE_URL)


def _get_conn():
    if _use_postgres():
        import psycopg2
        import psycopg2.extras

        conn = psycopg2.connect(settings.DATABASE_URL)
        return conn
    os.makedirs(os.path.dirname(settings.DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(settings.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create tables if they do not exist. Call at startup."""
    conn = _get_conn()
    try:
        if _use_postgres():
            cur = conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_documents (
                    id                SERIAL PRIMARY KEY,
                    doc_id            TEXT NOT NULL UNIQUE,
                    filename          TEXT NOT NULL,
                    domain            TEXT,
                    sub_domain        TEXT,
                    confidence        INTEGER,
                    processing_status TEXT,
                    is_duplicate      INTEGER DEFAULT 0,
                    is_book           INTEGER DEFAULT 0,
                    llm_failed        INTEGER DEFAULT 0,
                    entities_removed  INTEGER DEFAULT 0,
                    s3_json           TEXT,
                    s3_md             TEXT,
                    s3_pdf            TEXT,
                    s3_original       TEXT,
                    duration_ms       INTEGER,
                    session_id        TEXT,
                    processed_at      TEXT NOT NULL,
                    error             TEXT
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS failed_documents (
                    id          SERIAL PRIMARY KEY,
                    filename    TEXT NOT NULL,
                    stage       TEXT,
                    error       TEXT,
                    session_id  TEXT,
                    failed_at   TEXT NOT NULL
                )
                """
            )
            conn.commit()
            cur.close()
        else:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_documents (
                    id                INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id            TEXT NOT NULL UNIQUE,
                    filename          TEXT NOT NULL,
                    domain            TEXT,
                    sub_domain        TEXT,
                    confidence        INTEGER,
                    processing_status TEXT,
                    is_duplicate      INTEGER DEFAULT 0,
                    is_book           INTEGER DEFAULT 0,
                    llm_failed        INTEGER DEFAULT 0,
                    entities_removed  INTEGER DEFAULT 0,
                    s3_json           TEXT,
                    s3_md             TEXT,
                    s3_pdf            TEXT,
                    s3_original       TEXT,
                    duration_ms       INTEGER,
                    session_id        TEXT,
                    processed_at      TEXT NOT NULL,
                    error             TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS failed_documents (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename    TEXT NOT NULL,
                    stage       TEXT,
                    error       TEXT,
                    session_id  TEXT,
                    failed_at   TEXT NOT NULL
                )
                """
            )
            conn.commit()
    finally:
        conn.close()


def upsert_processed(doc: dict):
    """Insert or update a successfully processed document record."""
    conn = _get_conn()
    try:
        if _use_postgres():
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO processed_documents
                    (doc_id, filename, domain, sub_domain, confidence, processing_status,
                     is_duplicate, is_book, llm_failed, entities_removed,
                     s3_json, s3_md, s3_pdf, s3_original,
                     duration_ms, session_id, processed_at, error)
                VALUES
                    (%(doc_id)s, %(filename)s, %(domain)s, %(sub_domain)s, %(confidence)s, %(processing_status)s,
                     %(is_duplicate)s, %(is_book)s, %(llm_failed)s, %(entities_removed)s,
                     %(s3_json)s, %(s3_md)s, %(s3_pdf)s, %(s3_original)s,
                     %(duration_ms)s, %(session_id)s, %(processed_at)s, %(error)s)
                ON CONFLICT (doc_id) DO UPDATE SET
                    processing_status = EXCLUDED.processing_status,
                    confidence        = EXCLUDED.confidence,
                    processed_at      = EXCLUDED.processed_at
                """,
                doc,
            )
            conn.commit()
            cur.close()
        else:
            with _sqlite_write_lock:
                conn.execute(
                    """
                    INSERT INTO processed_documents
                        (doc_id, filename, domain, sub_domain, confidence, processing_status,
                         is_duplicate, is_book, llm_failed, entities_removed,
                         s3_json, s3_md, s3_pdf, s3_original,
                         duration_ms, session_id, processed_at, error)
                    VALUES
                        (:doc_id, :filename, :domain, :sub_domain, :confidence, :processing_status,
                         :is_duplicate, :is_book, :llm_failed, :entities_removed,
                         :s3_json, :s3_md, :s3_pdf, :s3_original,
                         :duration_ms, :session_id, :processed_at, :error)
                    ON CONFLICT(doc_id) DO UPDATE SET
                        processing_status = excluded.processing_status,
                        confidence        = excluded.confidence,
                        processed_at      = excluded.processed_at
                    """,
                    doc,
                )
                conn.commit()
    finally:
        conn.close()


def insert_failed(filename: str, stage: str, error: str, session_id: str = None):
    conn = _get_conn()
    try:
        if _use_postgres():
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO failed_documents (filename, stage, error, session_id, failed_at)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (filename, stage, error, session_id, datetime.utcnow().isoformat() + "Z"),
            )
            conn.commit()
            cur.close()
        else:
            with _sqlite_write_lock:
                conn.execute(
                    """
                    INSERT INTO failed_documents (filename, stage, error, session_id, failed_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        filename,
                        stage,
                        error,
                        session_id,
                        datetime.utcnow().isoformat() + "Z",
                    ),
                )
                conn.commit()
    finally:
        conn.close()


def get_document(doc_id: str) -> Optional[dict[str, Any]]:
    conn = _get_conn()
    try:
        if _use_postgres():
            import psycopg2.extras

            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT * FROM processed_documents WHERE doc_id = %s", (doc_id,))
                row = cur.fetchone()
                return dict(row) if row else None
        row = conn.execute(
            "SELECT * FROM processed_documents WHERE doc_id = ?", (doc_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_documents(limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    conn = _get_conn()
    try:
        if _use_postgres():
            import psycopg2.extras

            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    "SELECT * FROM processed_documents ORDER BY processed_at DESC LIMIT %s OFFSET %s",
                    (limit, offset),
                )
                return [dict(r) for r in cur.fetchall()]
        rows = conn.execute(
            "SELECT * FROM processed_documents ORDER BY processed_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
