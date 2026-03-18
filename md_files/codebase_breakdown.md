# Codebase Breakdown: Tax Document Processing Pipeline

## 1. Project Overview
This project is a **production-grade document processing pipeline** built with FastAPI. It is designed to ingest raw financial and tax-related documents (PDFs, Word docs, images, etc.), extract their text, classify them into specific tax domains (GST, IT, TDS, ROC), redact PII (Personally Identifiable Information), and store the structured results in S3 and CSV masters. It functions as a robust **asynchronous microservice** with a built-in monitoring UI and Prometheus metrics.

## 2. Folder Structure Explanation
- **[app/](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/csv_service.py#180-203)**: Core application logic.
    - **[app/main.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/main.py)**: FastAPI application initialization and router mounting.
    - **[app/config.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/config.py)**: Centralized configuration management (ENV variables, API keys, thresholds).
    - **[app/dependencies.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/dependencies.py)**: FastAPI dependencies (Service singletons with `lru_cache`).
    - **[app/metrics.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/metrics.py)**: Prometheus metrics definitions (counters, histograms).
    - **`app/routers/`**: API endpoint definitions (Health, Metrics, Status, Processing).
    - **`app/services/`**: Business logic layer (The "brain" of the system).
    - **`app/static/`**: Frontend assets (CSS, JS) for the monitoring UI.
    - **`app/templates/`**: HTML templates (Jinja2) for the UI.
- **`logs/`**: Persistent storage for structured JSON logs (`processing.log`).
- **`output/`**: Local cache for master CSV files before S3 synchronization.
- **`temp/`**: Local cache for file processing and OCR intermediate steps.
- **`tests/`**: Unit/Integration tests.

## 3. File-Level Breakdown

### Root Directory
- **`main.py`**: A 3-line entry point that runs the FastAPI app via `uvicorn`.
- **`requirements.txt`**: Project dependencies (fastapi, boto3, spacy, pytesseract, etc.).
- **`pytest.ini`**: Configuration for the test suite.
- **`.env`**: Secrets and environment-specific settings (API keys, S3 bucket names).

### `app/` Directory
- **`config.py`**: Defines the `Settings` class using `os.getenv`.
- **`main.py`**: Configures the FastAPI app, mounts static files, and includes routers with an `/api/cleaning` prefix.
- **`metrics.py`**: Global Prometheus metrics registry and exposition helper.
- **`dependencies.py`**: Provides injectable instances of `ProcessingService` and `S3Service`.

### `app/routers/` Directory
- **`health.py`**: Simple check for service availability.
- **`metrics.py`**: Exports Prometheus metrics for scraping.
- **`status.py`**: Real-time status of the pipeline and S3 bucket folder counts.
- **`processing.py`**: Primary API for triggering the pipeline (master, doc-only, book-only) and handling file uploads.

### `app/services/` Directory
- **`processing_service.py`**: Orchestrates the entire multi-stage pipeline across triage, documents, and books.
- **`extraction_service.py`**: Robust text extraction for 15+ file types with OCR and conversion fallbacks.
- **`classification_service.py`**: Hybrid classifier (LLM + Rules + Filename signals) for tax domains.
- **`pii_service.py`**: Span-based redaction engine using SpaCy and optimized RegEx.
- **`csv_service.py`**: Atomic, lock-protected CSV management with S3 sync.
- **`s3_service.py`**: Wrapper for `boto3` for file listing, download, upload, and relocation.
- **`logging_service.py`**: Structured JSON-lines logger for auditing and analytics.
- **`validation_service.py`**: Post-classification keyword guardrails to handle AI hallucinations.
- **`lock_service.py`**: File-based locking to prevent race conditions during heavy jobs.
- **`hashing_service.py`**: SHA256 content hashing for O(1) duplicate detection.
- **`json_builder.py`**: Schema definition for structured document/chunk records.
- **`text_cleaning_service.py`**: Sanitization of raw OCR/extracted text (removing emojis, noise).
- **`text_normalization_service.py`**: Whitespace collapse and casing prep for LLM.

## 4. Function-Level Breakdown (Key Services)

### `ProcessingService`
- **`run_full_pipeline`**: Resets state, runs Triage, then processes Documents and Books sequentially.
- **`process_unprocessed_files`**: Lists `raw/unprocessed/`, extracts text, and routes files to either `books/` or `documents/` based on length/content.
- **`_process_single_document`**: The core 10-step sequence: Download → Extract → Clean → Normalize → Classify → Validate → Redact → Hash → Store CSV → Move to S3 Processed.
- **`_handle_file_failure`**: Unified error handler that logs the fail, increments metrics, and moves the file to `raw/failed/`.

### `ExtractionService`
- **`extract_text`**: Detects file type and selects the best extraction method (pdfplumber, docx, pandas, etc.).
- **`_extract_doc_via_conversion`**: Headless LibreOffice (`soffice`) bridge to convert legacy `.doc` to `.docx`.
- **`_extract_pdf_ocr`**: Fallback to `pdf2image` + `pytesseract` if text layer is missing or corrupted.

### `ClassificationService`
- **`classify_document`**: Orchestrates a vote between LLM (GPT-4o-mini), keyword signals, and filename keywords.
- **`_llm_classification`**: Calls OpenRouter API with a strict JSON-forcing prompt and retry logic.

### `PIIService`
- **`redact`**: Multi-pass engine. First runs RegEx (PAN, Aadhaar, Phone, etc.), then SpaCy NER (Name, Location), resolves overlapping spans, and applies replacements in reverse order.

## 5. Key Observations
- **Design Patterns**: 
    - **Service Layer**: Business logic is strictly separated from API routers.
    - **Facade**: `ProcessingService` acts as a facade for specialized services.
    - **Dependency Injection**: Services are injected via `Depends()` in FastAPI routers.
- **Code Quality**: High modularity. Each service has a single responsibility.
- **Safety**: Robust use of `try...finally` for file cleanup and `filelock` for concurrency safety.
