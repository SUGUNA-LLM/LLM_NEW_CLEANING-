import mimetypes
import os
import threading
import time

import magic as python_magic
import redis.exceptions
from kombu.exceptions import OperationalError
from fastapi import APIRouter, Depends, Request, File, UploadFile, Form
from fastapi.responses import JSONResponse
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from typing import List
from app.services.processing_service import ProcessingService
from app.dependencies import get_processing_service
from app.config import settings
from app.services.lock_service import LockService
from app.limiter_config import limiter
from app.worker import (
    run_full_pipeline_task,
    run_doc_pipeline_task,
    run_book_pipeline_task,
)

router = APIRouter(prefix="/process", tags=["processing"])

# Celery talks to Redis; if the broker is down, fall back to a daemon thread
# so local dev and uploads still work without a running Redis.
_CELERY_BROKER_ERRORS = (OperationalError, redis.exceptions.ConnectionError)


def _dispatch_or_thread(
    processor: ProcessingService,
    lock: LockService,
    celery_task,
    session_id: str | None,
    mode: str,
):
    """Try Celery ``.delay()``; on broker failure run the same work in a thread (holds lock until done)."""
    try:
        task = celery_task.delay(session_id=session_id)
        lock.release()
        return task.id, "celery"
    except _CELERY_BROKER_ERRORS as exc:
        print(
            f"[PIPELINE] Celery broker unavailable ({exc!r}); "
            "running pipeline in a background thread."
        )
        if mode == "full":
            target = processor._run_full_pipeline_with_lock
            args = (session_id, lock)
        elif mode == "doc":
            target = processor._run_doc_pipeline_with_lock
            args = (session_id, lock)
        elif mode == "book":
            target = processor._run_book_pipeline_with_lock
            args = (session_id, lock)
        elif mode == "master":
            target = processor._run_pipeline_with_lock_release
            args = (lock,)
        else:
            raise RuntimeError(f"unknown dispatch mode: {mode}")
        threading.Thread(target=target, args=args, daemon=True).start()
        return "local", "thread"


ALLOWED_MIMES = {
    "application/pdf",
    "text/plain",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/json",
    "text/xml",
    "application/xml",
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/bmp",
    "image/webp",
    "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def _detect_upload_mime(local_path: str, filename: str) -> str:
    """MIME from libmagic, with fallbacks for Windows where magic strings may not be UTF-8."""
    try:
        return python_magic.from_file(local_path, mime=True)
    except (UnicodeDecodeError, UnicodeError, ValueError):
        pass
    except Exception:
        # Unexpected magic failures should not take down the upload endpoint
        pass

    guessed, _ = mimetypes.guess_type(filename)
    if guessed:
        return guessed

    try:
        with open(local_path, "rb") as f:
            head = f.read(8192)
        return python_magic.from_buffer(head, mime=True)
    except (UnicodeDecodeError, UnicodeError, ValueError, Exception):
        pass

    with open(local_path, "rb") as f:
        head = f.read(12)
    if head.startswith(b"%PDF"):
        return "application/pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if head.startswith(b"BM"):
        return "image/bmp"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head.startswith(b"PK\x03\x04"):
        fn = (filename or "").lower()
        if fn.endswith(".docx"):
            return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if fn.endswith(".xlsx"):
            return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if fn.endswith(".pptx"):
            return (
                "application/vnd.openxmlformats-officedocument.presentationml.presentation"
            )
        if fn.endswith(".doc"):
            return "application/msword"
        if fn.endswith((".xls", ".ppt")):
            return "application/vnd.ms-excel" if fn.endswith(".xls") else "application/vnd.ms-powerpoint"
    if head.startswith(b"{") or head.startswith(b"["):
        return "application/json"
    return "application/octet-stream"


# templating setup for UI pages
templates = Jinja2Templates(directory="app/templates")


@router.post("", summary="Master trigger: full pipeline in background")
def start_processing(processor: ProcessingService = Depends(get_processing_service)):
    """Trigger complete pipeline (unprocessed → documents + books) via background job.

    Returns immediately; processing happens asynchronously.
    """
    lock = LockService(lock_path="processing.lock")
    if not lock.acquire_non_blocking():
        return JSONResponse(
            status_code=409,
            content={
                "status": "busy",
                "message": "Another processing job is already running. Please wait until it completes.",
            },
        )

    tid, how = _dispatch_or_thread(
        processor, lock, run_full_pipeline_task, None, "master"
    )
    return {
        "status": "started",
        "task_id": tid,
        "session_id": None,
        "dispatch": how,
    }


@router.post("/documents", summary="Process documents only")
def process_documents_only(processor: ProcessingService = Depends(get_processing_service)):
    """Manually trigger document pipeline only."""
    lock = LockService(lock_path="processing.lock")
    if not lock.acquire_non_blocking():
        return JSONResponse(
            status_code=409,
            content={
                "status": "busy",
                "message": "Another processing job is already running. Please wait until it completes.",
            },
        )

    tid, how = _dispatch_or_thread(
        processor, lock, run_doc_pipeline_task, None, "doc"
    )
    return {
        "status": "started",
        "task_id": tid,
        "session_id": None,
        "dispatch": how,
    }


@router.post("/books", summary="Process books only")
def process_books_only(processor: ProcessingService = Depends(get_processing_service)):
    """Manually trigger book pipeline only."""
    lock = LockService(lock_path="processing.lock")
    if not lock.acquire_non_blocking():
        return JSONResponse(
            status_code=409,
            content={
                "status": "busy",
                "message": "Another processing job is already running. Please wait until it completes.",
            },
        )

    tid, how = _dispatch_or_thread(
        processor, lock, run_book_pipeline_task, None, "book"
    )
    return {
        "status": "started",
        "task_id": tid,
        "session_id": None,
        "dispatch": how,
    }


@router.get("/status", summary="Get real-time processing status")
def get_processing_status(
    processor: ProcessingService = Depends(get_processing_service),
):
    """Return current processing state and statistics.

    Includes:
    - is_processing: whether a job is currently running
    - current_state: idle | running | completed | error
    - last_run: ISO timestamp of last job start
    - stats: processed, review, duplicates, failed, total counts
    - error: error message if last run failed
    """
    return processor.get_status()


# ----------------------------------------------
# UI endpoints
# ----------------------------------------------
@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(request: Request):
    """Render the homepage with upload options."""
    return templates.TemplateResponse(
        "index.html", {"request": request, "api_prefix": settings.API_PREFIX}
    )


@router.get("/upload", response_class=HTMLResponse, include_in_schema=False)
def upload_page(request: Request, type: str):
    """Render upload form for a given type."""
    return templates.TemplateResponse(
        "upload.html",
        {"request": request, "type": type, "api_prefix": settings.API_PREFIX},
    )


@router.get("/progress", response_class=HTMLResponse, include_in_schema=False)
def progress_page(request: Request):
    """Render progress monitoring page."""
    return templates.TemplateResponse(
        "progress.html", {"request": request, "api_prefix": settings.API_PREFIX}
    )


@router.post("/upload", summary="Upload multiple files and trigger processing", response_model=None)
@limiter.limit("20/minute")
async def upload_file(
    request: Request,
    files: List[UploadFile] = File(...),
    doc_type: str = Form(...),
    processor: ProcessingService = Depends(get_processing_service),
):
    """Accept multiple file uploads, store to S3, and kick off the appropriate pipeline."""
    lock = LockService(lock_path="processing.lock")
    if not lock.acquire_non_blocking():
        return JSONResponse(
            status_code=409,
            content={
                "status": "busy",
                "message": "Another processing job is already running. Please wait until it completes.",
            },
        )

    session_id = f"sess_{int(time.time())}"

    os.makedirs("temp", exist_ok=True)
    try:
        for file in files:
            local_path = f"temp/{file.filename}"
            with open(local_path, "wb") as f:
                while chunk := await file.read(1024 * 1024):
                    f.write(chunk)

            detected_mime = _detect_upload_mime(local_path, file.filename or "")
            if detected_mime not in ALLOWED_MIMES:
                try:
                    os.remove(local_path)
                except OSError:
                    pass
                lock.release()
                return JSONResponse(
                    status_code=415,
                    content={
                        "status": "error",
                        "filename": file.filename,
                        "message": f"Rejected: unsupported content type '{detected_mime}'",
                    },
                )

            if doc_type == "documents":
                key = f"raw/documents/{session_id}/{file.filename}"
            elif doc_type == "books":
                key = f"raw/books/{session_id}/{file.filename}"
            else:
                key = f"raw/unprocessed/{session_id}/{file.filename}"

            if not processor.s3.upload_file_verified(local_path, key):
                try:
                    os.remove(local_path)
                except OSError:
                    pass
                lock.release()
                return JSONResponse(
                    status_code=502,
                    content={
                        "status": "error",
                        "filename": file.filename,
                        "message": "Upload to S3 failed or verification failed.",
                    },
                )
            try:
                os.remove(local_path)
            except OSError:
                pass

        if doc_type == "documents":
            celery_task = run_doc_pipeline_task
            mode = "doc"
        elif doc_type == "books":
            celery_task = run_book_pipeline_task
            mode = "book"
        else:
            celery_task = run_full_pipeline_task
            mode = "full"

        try:
            task = celery_task.delay(session_id=session_id)
            lock.release()
            tid = task.id
        except _CELERY_BROKER_ERRORS as exc:
            print(
                f"[PIPELINE] Celery broker unavailable ({exc!r}); "
                "running pipeline in a background thread."
            )
            if mode == "full":
                target = processor._run_full_pipeline_with_lock
                args = (session_id, lock)
            elif mode == "doc":
                target = processor._run_doc_pipeline_with_lock
                args = (session_id, lock)
            else:
                target = processor._run_book_pipeline_with_lock
                args = (session_id, lock)
            threading.Thread(target=target, args=args, daemon=True).start()
            tid = "local"

        return RedirectResponse(
            url=f"{settings.API_PREFIX}/process/progress?task_id={tid}",
            status_code=303,
        )
    except Exception:
        lock.release()
        raise
