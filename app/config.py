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

    # Pipeline Enhancements
    MAX_FILE_SIZE: int = 500 * 1024 * 1024  # 500MB
    CHUNK_SIZE: int = 1200
    CHUNK_OVERLAP: int = 150
    MAX_RETRIES: int = 3
    PROCESSING_TIMEOUT: int = 120  # seconds

    # PII Settings
    PII_REDACTION_THRESHOLD: float = float(os.getenv("PII_REDACTION_THRESHOLD", 0.3))

settings = Settings()