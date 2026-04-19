# Tax Document Cleaning Service

## 1. 🔹 Short Summary
The **Tax Document Cleaning Service** is a high-performance, production-grade pipeline designed to automate the ingestion, classification, and sanitization of unstructured tax documents. It leverages advanced LLMs (GPT-4o-mini) and robust NLP/OCR tools to transform raw files into redacted, structured data ready for downstream audit and analytics. This service exists to eliminate manual data entry, ensure compliance via PII redaction, and provide a single source of truth for tax document processing.

---

## 2. ⚡ Quick Start (2 Minutes)

### Step 1: Install Dependencies
```bash
# Create and activate virtual environment
py -3.11 -m venv venv
venv\Scripts\activate

.\venv311\Scripts\python.exe main.py

# Install core and supplemental dependencies
pip install python-multipart
pip install -r requirements.txt

# Download required SpaCy model
python -m spacy download en_core_web_sm
```

### Step 2: Start Server
```bash
python main.py
```

### Step 3: Open in Browser
```
http://localhost:5000
```

---

## 3. 🔄 Full Processing Flow
The pipeline follows a rigid sequential flow to ensure 100% data integrity and zero silent failures:

**Raw/Unprocessed**
↓
**File Segregation** (Distinguishes between standard Documents and multi-page Books)
↓
**Text Extraction** (OCR/Direct Extract/LibreOffice Conversion)
↓
**Cleaning** (Sanitizes raw text, removes noise/emojis)
↓
**Normalization** (Standardizes casing and whitespace for LLM)
↓
**Classification** (Predicts Domain: GST/IT/TDS/ROC and Sub-domain)
↓
**Confidence Validation** (Keyword-based guardrails vs. LLM confidence)
↓
**PII Redaction** (Removes PAN, Aadhaar, Names, Locations)
↓
**Hash Generation** (SHA256 content hashing)
↓
**Duplicate Detection** (O(1) lookup in master index)
↓
**CSV Storage** (Atomic append to master records)
↓
**Final Routing** (Moves file to S3: `processed/`, `review/`, or `failed/`)

---

## 4. ⚙️ Processing Flow (Detailed Stages)

1.  **Upload**: Files are accepted via a modern drag-and-drop UI and stored immediately in S3 under a unique `session_id`.
2.  **Segregation**: `ProcessingService` lists `raw/unprocessed/`, extracts a sample, and routes files to either `books/` or `documents/` based on length and content indicators (e.g., "Chapter", "Index").
3.  **Extraction**: Uses `ExtractionService` with support for PDF (pdfplumber), Word (python-docx), Images (Tesseract OCR), and legacy `.doc` (via Headless LibreOffice conversion).
4.  **Cleaning**: `TextCleaningService` removes non-BMP characters (emojis), repeated symbols, and normalizes internal whitespace.
5.  **Classification**: `ClassificationService` uses a hybrid approach:
    - **LLM**: GPT-4o-mini via OpenRouter for high-level semantics.
    - **Rules**: Keyword-based matching for immediate domain recognition.
    - **Signals**: Filename-based rescue if content is highly noisy.
6.  **Validation**: `ValidationService` checks for domain-specific keywords (e.g., "GSTIN" for GST). If absent, it applies a confidence penalty, potentially flagging the file for manual review.
7.  **PII Redaction**: `PIIService` uses RegEx for high-fidelity signals (Tax IDs) and **SpaCy NER** for contextual signals (Names/Locations), resolving overlaps as it goes.
8.  **Hashing**: `HashingService` ensures that the content hash is identical if the text is identical, regardless of the original file format.
9.  **CSV Append**: `CSVService` performs an atomic file update with a file lock, ensuring no data loss during concurrent processing.
10. **File Routing**: Moves the physical file in S3 to its final destination based on processing outcome:
    - `processed/`: High confidence success.
    - `review/`: Low confidence, requires human eyes.
    - `failed/`: Structural errors or extraction failure.
11. **Logging**: `LoggingService` writes a continuous JSON-lines log stream to `logs/processing.log` for real-time monitoring.

---

## 5. 🔌 API ENDPOINTS

### 1. Trigger Full Pipeline
- **Method**: `POST`
- **URL**: `/api/cleaning/process`
- **Purpose**: Kick off the master background job.
- **Request Body**: N/A
- **Response**: `{"status": "started", "message": "Processing job initiated."}`
- **CURL**: `curl -X POST http://localhost:5000/api/cleaning/process`

### 2. Upload and Process
- **Method**: `POST`
- **URL**: `/api/cleaning/process/upload`
- **Purpose**: Upload multiple files and trigger the appropriate pipeline.
- **Body**: `multipart/form-data` with `files` and `doc_type`.
- **Response**: Redirects to `/progress`.

### 3. Check Status
- **Method**: `GET`
- **URL**: `/api/cleaning/status`
- **Purpose**: Get real-time stats and current processing stage.
- **Response Example**:
```json
{
    "is_processing": true,
    "current_stage": "Processing documents",
    "stats": {"processed": 10, "failed": 1, "total": 12}
}
```

---

## 6. 📊 CSV STRUCTURE EXPLANATION

The system maintains a master index in `output/master_documents.csv`.

| Column | Meaning |
| :--- | :--- |
| **domain** | Main tax domain (GST, IT, TDS, ROC) |
| **sub_domain** | Document type (NOTICE, FORM, CHALLAN, etc.) |
| **clean_text** | Redacted and sanitized text content |
| **original_filename** | User's original file name |
| **file_hash** | SHA256 of the cleaned text (for deduplication) |
| **processing_status** | `AUTO_APPROVED` or `REVIEW` |

---

## 7. 🖥️ UI EXPLANATION
- **Home Page**: Select between `Smart Pipeline` (all files), `Documents Only`, or `Books Only`.
- **Upload Dropzone**: Supports drag-and-drop with real-time per-file upload progress.
- **Progress Screen**: Polls the `/status` API to show a real-time progress bar, total counts, and current phase.
- **Completion Screen**: Freezes logs and shows a summary of passed vs. failed files upon job completion.

---

## 8. 🔐 ENVIRONMENT VARIABLES
| Variable | Description |
| :--- | :--- |
| `OPENAI_API_KEY` | Key for OpenAI (if used directly). |
| `OPENROUTER_API_KEY` | Primary key for GPT-4o-mini classification. |
| `AWS_ACCESS_KEY_ID` | Access key for S3 bucket. |
| `AWS_SECRET_ACCESS_KEY` | Secret key for S3 bucket. |
| `S3_BUCKET_NAME` | Name of the target S3 bucket. |
| `CONFIDENCE_THRESHOLD` | Threshold for `AUTO_APPROVED` status (default: 85). |

---

## 9. ⚠️ ERROR HANDLING & LOGGING
- **Unified Failure Handler**: All errors route to `_handle_file_failure`, which logs the error stack to JSON, increments Prometheus `FAILED_DOCS`, and moves the file to `raw/failed/`.
- **Locking System**: `LockService` prevents concurrent overlapping runs using a local `processing.lock` file.
- **Silent Failure Prevention**: The system uses strict extraction checks; empty text results in an immediate `Exception` rather than a "empty success".

---

## 10. 🚀 PRODUCTION NOTES
- **Scalability**: For high volume, transition from `BackgroundTasks` to a distributed queue like **Celery/Redis**.
- **Storage**: Migrate `master_documents.csv` to a relational database (**PostgreSQL**) when row counts exceed $10^5$.
- **Performance**: Use the `metrics_endpoint` to monitor throughput and adjust Tesseract thread counts.

---

## 11. ⚠️ LIMITATIONS
- **Scaling**: The system currently scales vertically using `BackgroundTasks`. For high-volume horizontal scaling, a distributed task queue like **Celery** is recommended.
- **Concurrency**: Local file-based locking prevents overlapping runs on a single instance but does not coordinate across multi-node deployments.
- **Master Index**: The use of a **CSV master index** is ideal for up to 100k records. Beyond this, migration to a relational database (**PostgreSQL**) is advised for query performance and data integrity.
- **OCR Intensity**: Processing large batches of scanned PDFs is CPU-intensive and may impact API responsiveness if not isolated to worker nodes.
