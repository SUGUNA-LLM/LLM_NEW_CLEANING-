import os
from fastapi import APIRouter, Depends, BackgroundTasks, Request, File, UploadFile, Form, HTTPException
from fastapi.responses import JSONResponse
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from typing import List
from pydantic import BaseModel
from app.services.processing_service import ProcessingService
from app.dependencies import get_processing_service
from app.config import settings
from app.services.lock_service import LockService

router = APIRouter(prefix="/process", tags=["processing"])

# templating setup for UI pages
templates = Jinja2Templates(directory="app/templates")


class ProcessRequest(BaseModel):
    input_bucket: str = "my-tax-bucket"


@router.post("", summary="Master trigger: full pipeline in background")
def start_processing(
    background_tasks: BackgroundTasks,
    processor: ProcessingService = Depends(get_processing_service),
):
    """Trigger complete pipeline (unprocessed → documents + books) via background job.

    Returns immediately; processing happens asynchronously.
    """
    # Acquire lock to prevent concurrent runs
    lock = LockService(lock_path="processing.lock")
    if not lock.acquire_non_blocking():
        return JSONResponse(status_code=409, content={"status": "busy", "message": "Another processing job is already running. Please wait until it completes."})

    background_tasks.add_task(processor._run_pipeline_with_lock_release, lock)
    return {"status": "started", "message": "Processing job initiated."}


@router.post("/documents", summary="Process documents only")
def process_documents_only(
    background_tasks: BackgroundTasks,
    processor: ProcessingService = Depends(get_processing_service),
):
    """Manually trigger document pipeline only."""
    # Acquire lock to prevent concurrent runs
    lock = LockService(lock_path="processing.lock")
    if not lock.acquire_non_blocking():
        return JSONResponse(status_code=409, content={"status": "busy", "message": "Another processing job is already running. Please wait until it completes."})

    background_tasks.add_task(processor._run_doc_pipeline_with_lock, None, lock)
    return {"status": "started", "message": "Document processing initiated."}


@router.post("/books", summary="Process books only")
def process_books_only(
    background_tasks: BackgroundTasks,
    processor: ProcessingService = Depends(get_processing_service),
):
    """Manually trigger book pipeline only."""
    # Acquire lock to prevent concurrent runs
    lock = LockService(lock_path="processing.lock")
    if not lock.acquire_non_blocking():
        return JSONResponse(status_code=409, content={"status": "busy", "message": "Another processing job is already running. Please wait until it completes."})

    background_tasks.add_task(processor._run_book_pipeline_with_lock, None, lock)
    return {"status": "started", "message": "Book processing initiated."}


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
    # include API prefix for client-side construction of URLs
    return templates.TemplateResponse("index.html", {"request": request, "api_prefix": settings.API_PREFIX})


@router.get("/upload", response_class=HTMLResponse, include_in_schema=False)
def upload_page(request: Request, type: str):
    """Render upload form for a given type."""
    return templates.TemplateResponse(
        "upload.html", {"request": request, "type": type, "api_prefix": settings.API_PREFIX}
    )


@router.get("/progress", response_class=HTMLResponse, include_in_schema=False)
def progress_page(request: Request):
    """Render progress monitoring page."""
    return templates.TemplateResponse("progress.html", {"request": request, "api_prefix": settings.API_PREFIX})


@router.post("/upload", summary="Upload multiple files and trigger processing", response_model=None)
async def upload_file(
    files: List[UploadFile] = File(...),
    doc_type: str = Form(...),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    processor: ProcessingService = Depends(get_processing_service),
):
    """Accept multiple file uploads, store to S3, and kick off the appropriate pipeline."""
    # Acquire lock to prevent concurrent runs and state interference
    lock = LockService(lock_path="processing.lock")
    if not lock.acquire_non_blocking():
        return JSONResponse(status_code=409, content={"status": "busy", "message": "Another processing job is already running. Please wait until it completes."})

    import time
    session_id = f"sess_{int(time.time())}"
    
    os.makedirs("temp", exist_ok=True)
    for file in files:
        # save locally
        local_path = f"temp/{file.filename}"
        with open(local_path, "wb") as f:
            f.write(await file.read())

        # Unique path: raw/{type}/{session_id}/{filename}
        if doc_type == "documents":
            key = f"raw/documents/{session_id}/{file.filename}"
        elif doc_type == "books":
            key = f"raw/books/{session_id}/{file.filename}"
        else:
            key = f"raw/unprocessed/{session_id}/{file.filename}"
            
        processor.s3.upload_file(local_path, key)
        # Cleanup local file after S3 upload
        try:
            os.remove(local_path)
        except:
            pass

    # Trigger processing once after all files are uploaded with session awareness
    if doc_type == "documents":
        background_tasks.add_task(processor._run_doc_pipeline_with_lock, session_id, lock)
    elif doc_type == "books":
        background_tasks.add_task(processor._run_book_pipeline_with_lock, session_id, lock)
    else:
        background_tasks.add_task(processor._run_full_pipeline_with_lock, session_id, lock)

    # redirect to progress page
    return RedirectResponse(url=f"{settings.API_PREFIX}/process/progress", status_code=303)
