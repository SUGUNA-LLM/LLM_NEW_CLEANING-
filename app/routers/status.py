from fastapi import APIRouter, Depends
from app.services.processing_service import ProcessingService
from app.dependencies import get_processing_service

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
