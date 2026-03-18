# System Design: Tax Document Processing Pipeline

## 1. Tech Stack
- **Language**: Python 3.9+
- **API Framework**: FastAPI (with Pydantic for validation)
- **Infrastructure**: AWS S3 (via Boto3), Prometheus (for monitoring)
- **NLP & OCR**:
    - **SpaCy** (`en_core_web_sm`): Named Entity Recognition (NER) for PII.
    - **Tesseract OCR**: Image-to-text extraction.
    - **pdf2image / pdfplumber / PyPDF2**: PDF processing.
    - **LibreOffice (soffice)**: Legacy `.doc` conversion.
- **LLM**: GPT-4o-mini (via OpenRouter API).
- **Storage**: Master CSV (Local + S3 sync) and structured JSON-lines logs.

## 2. Architecture Style
The system follows a **Modular Monolith** architecture with a clear **Service Layer** separation. 
- **Standalone Microservice**: It acts as an independent pipeline that communicates via S3 and REST APIs.
- **Why this design?** To handle long-running, CPU-intensive I/O tasks asynchronously without blocking the main event loop, while keeping complexity low enough for rapid iteration and maintenance.

## 3. Design Decisions
### Asynchronous Processing
Uses FastAPI's `BackgroundTasks` to allow the user to upload and receive an immediate `303 Redirect` while the heavy lifting starts in the background.

### Hybrid Classification
The pipeline uses a "Swiss Army Knife" classifier:
1.  **LLM (Primary)**: For semantic nuance.
2.  **Keyword Rules (Fallback/Boost)**: Matches common tax terms (GSTIN, PAN).
3.  **Filename Signals (Rescue)**: Uses the file name itself (e.g., `GSTR-1.pdf`) to rescue classification if content is unclear.

### Span-Based Redaction
Tokens are replaced before storage but after classification. Using span resolution ensures that overlapping detections (e.g., a phone number inside an address) don't corrupt the final text.

### Atomic Storage
[CSVService](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/csv_service.py#22-203) implements a strict **Atomic File Update** pattern:
1.  Sync from S3.
2.  Lock local file.
3.  Write to temp file.
4.  `fsync` and atomic `os.replace`.
5.  Sync back to S3.
*This prevents data corruption during concurrent append operations.*

## 4. Models & Algorithms
- **GPT-4o-mini**: Used for its cost-to-performance ratio in structured JSON extraction.
- **Tesseract (LSTM-based)**: For robust OCR of scanned tax returns.
- **Regex Heuristics**: Deterministic identification of Indian tax IDs (PAN, Aadhaar, GSTIN).
- **Page Count Estimation**: Used in Triage to separate massive "Books" from standard "Documents".

## 5. Core Features
- **Auto-Approval**: Documents with >85% confidence are routed to [processed/](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/logging_service.py#31-68).
- **Duplicate Prevention**: SHA256 content hashing prevents the same document from being indexed twice.
- **Headless Conversion**: Supports legacy Office formats through subprocess execution.
- **Real-Time Progress**: Polling-based UI shows per-file status (Uploading → Triage → Processing).

## 6. Advantages
- **Scalability**: Can handle massive files (Books) by chunking and streaming.
- **Reliability**: Hardened loops and [_handle_file_failure](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/processing_service.py#600-624) ensure no file is ever lost or skipped.
- **Observability**: Direct Prometheus integration for tracking success/failure rates in real-time.

## 7. Limitations
- **Scaling Verticality**: Since it uses `BackgroundTasks` on a single node, vertical scaling is the only option without a job queue (like Celery/RabbitMQ).
- **OCR CPU Intensity**: Heavy OCR jobs on large PDFs can consume VPC resources quickly.
- **Synchronous CSV Append**: While atomic, the CSV append is synchronous and could become as bottleneck with 100+ concurrent workers.

## 8. Improvements
- **Task Queue**: Move [ProcessingService](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/processing_service.py#47-660) to a distributed Celery worker to support horizontal scaling.
- **API Gateway**: Implement JWT authentication and rate limiting for multi-tenant production use.
- **DB Transition**: Migrate from master CSVs to a proper relational database (PostgreSQL) as the row count exceeds 100k.
- **LLM Batching**: Batch classification requests to reduce per-document latency.

## 9. End-to-End Flow Summary (Simple Terms)
A user drops a tax file onto the website. The server catches it, tosses it into a secure S3 bucket, and starts a background engine. This engine reads the file, cleans the text, identifies if it's a GST or Income Tax file, hides the person's sensitive ID numbers, checks if it's a duplicate, and then saves it in the right folder. The user watches a progress bar move from "Waiting" to "Done".
