from fastapi import APIRouter
from datetime import datetime

router = APIRouter()

@router.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "tax-ai-pipeline",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
