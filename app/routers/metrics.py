from fastapi import APIRouter, Response
from app.metrics import metrics_endpoint

router = APIRouter(prefix="/metrics", tags=["metrics"])

@router.get("", summary="Prometheus metrics")
def get_metrics():
    """Return Prometheus exposition format metrics."""
    data = metrics_endpoint()
    return Response(content=data, media_type="text/plain; version=0.0.4")
