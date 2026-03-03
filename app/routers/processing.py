import os
from fastapi import APIRouter, Depends, BackgroundTasks, Request, File, UploadFile, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from typing import List
from pydantic import BaseModel
from app.services.processing_service import ProcessingService
from app.dependencies import get_processing_service
from app.config import settings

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
    background_tasks.add_task(processor.run_full_pipeline)
    return {"status": "started", "message": "Processing job initiated."}


@router.post("/documents", summary="Process documents only")
def process_documents_only(
    background_tasks: BackgroundTasks,
    processor: ProcessingService = Depends(get_processing_service),
):
    """Manually trigger document pipeline only."""
    background_tasks.add_task(processor.process_documents)
    return {"status": "started", "message": "Document processing initiated."}


@router.post("/books", summary="Process books only")
def process_books_only(
    background_tasks: BackgroundTasks,
    processor: ProcessingService = Depends(get_processing_service),
):
    """Manually trigger book pipeline only."""
    background_tasks.add_task(processor.process_books)
    return {"status": "started", "message": "Book processing initiated."}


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
    for file in files:
        # save locally
        local_path = f"temp/{file.filename}"
        with open(local_path, "wb") as f:
            f.write(await file.read())

        if doc_type == "documents":
            key = f"raw/documents/{file.filename}"
        elif doc_type == "books":
            key = f"raw/books/{file.filename}"
        else:
            key = f"raw/unprocessed/{file.filename}"
            
        processor.s3.upload_file(local_path, key)
        # Cleanup local file after S3 upload
        try:
            os.remove(local_path)
        except:
            pass

    # Trigger processing once after all files are uploaded
    if doc_type == "documents":
        background_tasks.add_task(processor.process_documents)
    elif doc_type == "books":
        background_tasks.add_task(processor.process_books)
    else:
        background_tasks.add_task(processor.run_full_pipeline)

    # redirect to progress page
    # Use configured API prefix so redirects remain correct when the router is mounted
    return RedirectResponse(url=f"{settings.API_PREFIX}/process/progress", status_code=303)
