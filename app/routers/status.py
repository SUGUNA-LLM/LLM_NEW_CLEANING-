from fastapi import APIRouter, Depends, HTTPException
from app.services.processing_service import ProcessingService
from app.dependencies import get_processing_service
from app.services import db_service

router = APIRouter(prefix="/status", tags=["status"])


@router.get("", summary="Get real-time processing status")
def get_status(processor: ProcessingService = Depends(get_processing_service)):
    """Return current processing state and statistics.

    Includes:
    - is_processing: whether a job is currently running
    - current_state: idle | running | completed | error
    - last_run: ISO timestamp of last job start
    - stats: processed, review, duplicates, failed, total counts
    - error: error message if last run failed
    """
    return processor.get_status()


@router.get("/bucket", summary="Check S3 bucket folder counts")
def bucket_status(processor: ProcessingService = Depends(get_processing_service)):
    """Quick overview of S3 bucket prefixes."""
    s3 = processor.s3
    prefixes = ["raw/", "processed/", "review/", "failed/"]
    counts = {}
    for prefix in prefixes:
        items = s3.list_files(prefix)
        counts[prefix] = len(items)
    return {"s3_counts": counts}


@router.get("/documents", summary="List processed documents from DB")
def list_processed_documents(limit: int = 100, offset: int = 0):
    """Return processed document records from the metadata DB."""
    return {"documents": db_service.list_documents(limit=limit, offset=offset)}


@router.get("/documents/{doc_id}", summary="Get single document metadata")
def get_document_metadata(doc_id: str):
    doc = db_service.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/task/{task_id}", summary="Get Celery task status")
def get_task_status(
    task_id: str, processor: ProcessingService = Depends(get_processing_service)
):
    if task_id == "local":
        st = processor.get_status()
        return {
            "task_id": task_id,
            "state": "RUNNING" if st.get("is_processing") else "IDLE",
            "info": "In-process fallback (broker unavailable); use GET /status for progress.",
        }

    from app.worker import celery_app

    result = celery_app.AsyncResult(task_id)
    return {
        "task_id": task_id,
        "state": result.state,
        "info": str(result.info) if result.info else None,
    }
