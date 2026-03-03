from functools import lru_cache
from app.services.processing_service import ProcessingService
from app.services.s3_service import S3Service


@lru_cache()
def get_processing_service() -> ProcessingService:
    return ProcessingService()


@lru_cache()
def get_s3_service() -> S3Service:
    return S3Service()
