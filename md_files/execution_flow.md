# Execution Flow: Tax Document Processing Pipeline

## 1. Entry Point
The system is a FastAPI application. The main entry point for the server is [app/main.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/main.py).
- **Start Command**: `python run.py` (which calls [main.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/main.py)).
- **Initial Connection**: The user accesses the UI at `/` or sends a `POST` request to `/api/cleaning/process/upload`.

## 2. Step-by-Step Flow (Request → Internal → Output)

### Step 1: File Upload (API Trigger)
- **Route**: `POST /api/cleaning/process/upload` in [app/routers/processing.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/routers/processing.py).
- **Action**: 
    1.  Acquires a non-blocking lock using [LockService](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/lock_service.py#5-44) to ensure only one job runs at a time.
    2.  Generates a `session_id`.
    3.  Iterates through uploaded files, saves them to a local `temp/` folder, and uploads them to S3 under the `raw/unprocessed/{session_id}/` prefix.
    4.  Adds the [ProcessingService](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/processing_service.py#47-660) pipeline task to `BackgroundTasks`.
    5.  Returns a `303 Redirect` to the `/progress` page.

### Step 2: Background Task Initialization
- **Function**: [_run_full_pipeline_with_lock](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/processing_service.py#629-635) in [app/services/processing_service.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/processing_service.py).
- **Action**: Resets the internal state (stats, timers) and calls [run_full_pipeline](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/processing_service.py#213-267).

### Step 3: Phase 1 - Triage (Segregation)
- **Function**: [process_unprocessed_files](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/processing_service.py#118-199).
- **Sub-flow**:
    1.  Lists all files in `raw/unprocessed/`.
    2.  For each file:
        -   Downloads to `temp/`.
        -   Extracts text using [ExtractionService](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/extraction_service.py#16-342).
        -   Determines if it's a **Book** (based on length/indicators) or a **Document**.
        -   Moves the file in S3 to either `raw/books/` or `raw/documents/`.
        -   Deletes the local `temp/` file.

### Step 4: Phase 2 - Document Processing (The 10-Step Pipeline)
- **Function**: [_process_single_document](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/processing_service.py#325-451).
- **Execution Order**:
    1.  **Download**: Pulls the file from S3 `raw/documents/` to local `temp/`.
    2.  **Extraction**: `ExtractionService.extract_text` uses MIME/Extension to pick the extractor (PDF, Word, OCR, etc.).
    3.  **Cleaning**: `TextCleaningService.clean` removes emojis and noise.
    4.  **Normalization**: [normalize_text](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/text_normalization_service.py#17-43) prepares text for LLM (casing/whitespace).
    5.  **Classification**: `ClassificationService.classify_document` calls GPT-4o-mini via OpenRouter.
    6.  **Validation**: `ValidationService.adjust_confidence` applies keyword guardrails.
    7.  **PII Redaction**: `PIIService.redact` removes sensitive info (PAN, Aadhaar, Names).
    8.  **Hashing**: [HashingService](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/hashing_service.py#4-44) generates a content-based SHA256 hash.
    9.  **Duplicate Detection**: [CSVService](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/csv_service.py#22-203) checks the hash against the master CSV.
    10. **Storage**: Appends a record to the master CSV and moves the file to S3 [processed/](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/logging_service.py#31-68) or `review/`.

### Step 5: Phase 3 - Book Processing
- **Function**: [_process_single_book](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/processing_service.py#505-576).
- **Action**: Similar to documents but focuses on chunking large text (30k chars) and skips classification/PII redaction.

### Step N: Completion
- **Action**: Releases the `processing.lock`. Updates Prometheus metrics. UI [status](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/routers/status.py#8-20) endpoint now returns `idle`.

## 3. Data Flow & Transformation
1.  **Raw Blob**: Binary file on disk/S3.
2.  **Extracted Text**: UTF-8 string containing all raw content (normalized to NFKC).
3.  **Cleaned Text**: SANITIZED UTF-8 string (no emojis/illegal symbols).
4.  **Metadata Overlay**: Domain, Sub-domain, and Confidence scores added.
5.  **Redacted Text**: Tokenized text (e.g., [(NAME)](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/routers/processing.py#90-95) replaced "John Doe").
6.  **Structured Record**: JSON object containing text + metadata.
7.  **Master Record**: Single row in `master_documents.csv`.

## 4. Pipeline Flow Diagram

```text
Raw Upload 
    ↓
[S3: raw/unprocessed]
    ↓
Extraction & Triage
    ↓ --------------------------
    ↓                          ↓
[S3: raw/documents]        [S3: raw/books]
    ↓                          ↓
Text Cleaning              Text Cleaning
    ↓                          ↓
Classification & LLM       Chunking (30k chars)
    ↓                          ↓
PII Redaction              Duplicate Check
    ↓                          ↓
Duplicate Check            CSV Storage
    ↓                          ↓
Final S3 Move              Final S3 Move
(processed/ or review/)    (processed/)
```

## 5. Sequence Representation (Internal Call Stack)
```text
Router.upload_file()
 └── S3Service.upload_file() (to raw/unprocessed)
 └── BackgroundTask: ProcessingService.run_full_pipeline()
      └── process_unprocessed_files()
           └── ExtractionService.extract_text()
           └── S3Service.move_file() (to documents/ or books/)
      └── process_documents()
           └── _process_single_document()
                └── S3Service.download_file()
                └── ExtractionService.extract_text()
                └── ClassificationService.classify_document()
                     └── GPT-4o-mini (OpenRouter API)
                └── PIIService.redact() (Regex + SpaCy)
                └── CSVService.append_documents()
                └── S3Service.move_file() (to processed/)
      └── metrics.observe() (Prometheus)
```
