# System Documentation: Tax Document Cleaning Service

## 1. 🛠️ Tech Stack
- **Languages**: Python 3.11+
- **Backend Framework**: FastAPI (v0.109.2) - Chosen for high-performance async capabilities and JSON-centric design.
- **Web Server**: uvicorn (v0.27.1)
- **NLP/ML Engines**:
    - **OpenRouter API** (GPT-4o-mini): Primary reasoning engine for classification.
    - **spaCy** (`en_core_web_sm`): Production-grade entity recognition for PII.
- **Extraction Tools**: 
    - **pdfplumber**, **PyPDF2**: PDF text extraction.
    - **pytesseract**: OCR for scanned images/PDFs.
    - **python-docx**, **pandas**: Structured format handling (.docx, .xls, .csv).
- **Storage**: Amazon S3 (via Boto3) for distributed file storage. Master indices are kept in high-performance local CSVs with S3 synchronization.
- **Monitoring**: Prometheus Client for exporting system metrics.

## 2. 🧠 Core Application Logic
The system is driven by an **asynchronous event loop**. When a job starts, `ProcessingService` takes over, managing a state machine that transitions files through triage and cleaning. Each file acts as an atomic unit of work, ensuring that a failure in one document does not crash the entire process.

## 3. 📂 Essential Files
- `app/main.py`: The heart of the API, where all routers and middle-ware are registered.
- `app/services/processing_service.py`: The "orchestrator" that defines the sequence of operations for each file.
- `app/services/extraction_service.py`: Handles the high complexity of multi-format support and OCR fallbacks.
- `app/services/classification_service.py`: Implements the hybrid logic (LLM + Rule Based) for domain identification.
- `app/dependencies.py`: Ensures singletons for heavyweight services like `S3Service` and `ProcessingService` are globally accessible.
- `app/config.py`: The single source of truth for all environment-level settings.

## 4. 📁 Folder Structure Explanation
- `/app`: Root of all source code.
    - `/routers`: API path-based routing (health, metrics, logic).
    - `/services`: Specialized modular services (PII, S3, Classification).
    - `/static`, `/templates`: UI assets for the real-time monitoring dashboard.
- `/md_files`: Archived documentation and previous session reports.
- `/output`: Local cache for master CSV files.
- `/logs`: Log files in JSON-lines format.
- `/temp`: Temporary directory for local processing and OCR intermediate files.

## 5. 🏛️ System Architecture
The system is a **Modular Monolith** designed for microservice deployment.
- **Flow**: User ➔ UI (script.js) ➔ FastAPI Router ➔ Background Task ➔ Processing Service ➔ Specialized Services (Extraction, PII, etc.) ➔ S3/CSV Persistence.

## 6. 🔄 Execution Flow (Lifecycle)
1. **Request Received**: API endpoint receives a task.
2. **Lock Acquired**: `LockService` prevents concurrent overlapping jobs on the same server.
3. **Download**: Original file is pulled from S3 to local `temp/`.
4. **Transform**: Text is extracted, cleaned, and normalized.
5. **Enrich**: LLM classifies and PII engine redacts.
6. **Finalize**: Record is appended to CSV; file is moved to final S3 folder.
7. **Cleanup**: Local temp files are deleted; lock is released.

## 7. 🤖 Models Used
- **Classification**: `gpt-4o-mini` - Chosen for its speed and precise JSON output.
- **OCR**: `Tesseract-OCR` - The industry standard for open-source optical character recognition.
- **NER**: `spaCy` - Fast and efficient for identifying names and locations in large text streams.

## 8. ✅ Advantages
- **Robustness**: Hardened loops and unified failure handlers ensure the pipeline never stops prematurely.
- **Visibility**: Real-time progress bar and structured logs provide deep observability.
- **Flexibility**: Supports 15+ file formats with built-in fallback mechanisms (OCR and Conversion).

## 9. ⚠️ Limitations
- **Scaling**: Currently scales vertically using `BackgroundTasks`. Horizontal scaling would require a message queue (e.g., Celery).
- **Concurrency**: Local file locks prevent multiple concurrent jobs on a single machine.
- **CSV Storage**: Performance may degrade with millions of rows; a SQL database would be needed eventually.

## 10. 🚀 Improvements
- **Integration**: Transition to a job queue (Redis/RabbitMQ) for better distributed processing.
- **Database**: Move master records from CSV to PostgreSQL/SQLAlchemy.
- **Performance**: Implement batch classification requests to the LLM to reduce per-document Overhead.
