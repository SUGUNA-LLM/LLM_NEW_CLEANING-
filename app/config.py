import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY")
    OPENROUTER_API_KEY: str = os.getenv("OPENROUTER_API_KEY")
    AWS_ACCESS_KEY_ID: str = os.getenv("AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY: str = os.getenv("AWS_SECRET_ACCESS_KEY")
    AWS_REGION: str = os.getenv("AWS_REGION")
    S3_BUCKET_NAME: str = os.getenv("S3_BUCKET_NAME")
    CONFIDENCE_THRESHOLD: int = int(os.getenv("CONFIDENCE_THRESHOLD", 85))
    # API prefix applied to all endpoints (used to avoid editing each route)
    API_PREFIX: str = os.getenv("API_PREFIX", "/api/cleaning")

    # Default server port for the standalone runner (main.py)
    SERVER_PORT: int = int(os.getenv("SERVER_PORT", 5000))

    # Minimum text length for successful extraction
    MIN_TEXT_EXTRACTED: int = int(os.getenv("MIN_TEXT_EXTRACTED", 50))
    # If extracted text is below this, allow OCR fallback for PDFs
    OCR_TRIGGER_CHARS: int = int(os.getenv("OCR_TRIGGER_CHARS", 200))

    # Pipeline Enhancements
    MAX_FILE_SIZE: int = 500 * 1024 * 1024  # 500MB
    CHUNK_SIZE: int = 1200
    CHUNK_OVERLAP: int = 150
    MAX_RETRIES: int = 3
    PROCESSING_TIMEOUT: int = 120  # seconds
    # Large PDFs/books with OCR can take longer than normal documents.
    BOOK_PROCESSING_TIMEOUT: int = int(os.getenv("BOOK_PROCESSING_TIMEOUT", 600))  # seconds

    # Parallelism
    MAX_CONCURRENT_FILES: int = int(os.getenv("MAX_CONCURRENT_FILES", 4))

    # "Book" detection (used to adjust pipeline, not a separate pipeline)
    BOOK_FILE_SIZE_THRESHOLD: int = int(os.getenv("BOOK_FILE_SIZE_THRESHOLD", 20 * 1024 * 1024))  # 20MB

    # PII Settings
    PII_REDACTION_THRESHOLD: float = float(os.getenv("PII_REDACTION_THRESHOLD", 0.3))

    # External tools (no hardcoded Windows paths)
    TESSERACT_CMD: str = os.getenv("TESSERACT_CMD", "tesseract")
    LIBREOFFICE_CMD: str = os.getenv("LIBREOFFICE_CMD", "soffice")

    # Webhooks
    WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "")
    WEBHOOK_SECRET: str = os.getenv("WEBHOOK_SECRET", "")

    # Database: PostgreSQL (preferred) or SQLite fallback via DB_PATH
    DATABASE_URL: str | None = os.getenv("DATABASE_URL") or None
    DB_PATH: str = os.getenv("DB_PATH", "data/pipeline.db")

    # Celery / Redis
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # Expose /test-s3 and similar only when explicitly enabled (not for production)
    ENABLE_DEBUG_ROUTES: bool = os.getenv("ENABLE_DEBUG_ROUTES", "0") == "1"

settings = Settings()