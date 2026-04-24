"""Celery worker definition for async pipeline execution."""

import os

from celery import Celery

from app.config import settings

REDIS_URL = settings.REDIS_URL

celery_app = Celery(
    "tax_pipeline",
    broker=REDIS_URL,
    backend=REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
)


@celery_app.task(bind=True, name="run_full_pipeline", max_retries=0)
def run_full_pipeline_task(self, session_id: str = None):
    from app.dependencies import get_processing_service

    svc = get_processing_service()
    svc.run_full_pipeline(session_id=session_id)


@celery_app.task(bind=True, name="run_doc_pipeline", max_retries=0)
def run_doc_pipeline_task(self, session_id: str = None):
    from app.dependencies import get_processing_service

    svc = get_processing_service()
    svc._reset_state()
    svc.process_documents(session_id=session_id)
    svc._finalize_state()


@celery_app.task(bind=True, name="run_book_pipeline", max_retries=0)
def run_book_pipeline_task(self, session_id: str = None):
    from app.dependencies import get_processing_service

    svc = get_processing_service()
    svc._reset_state()
    svc.process_books(session_id=session_id)
    svc._finalize_state()
