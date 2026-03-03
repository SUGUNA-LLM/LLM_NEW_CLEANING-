# Tax AI Pipeline - Quick Start Guide

## Setup (One-Time)

```bash
# Create virtual environment and activate
python -m venv venv
venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requiesment.txt

# Configure environment
cp .env.example .env
# Edit .env:
# - OPENROUTER_API_KEY=your_key
# - AWS_ACCESS_KEY_ID=your_key
# - AWS_SECRET_ACCESS_KEY=your_key
# - AWS_REGION=us-east-1
# - S3_BUCKET_NAME=my-tax-bucket
# - CONFIDENCE_THRESHOLD=85
```

## Run the Service

### Development
```bash
python main.py
```

### Production
```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 5000 --workers 4
```

## API Endpoints

### Health Check
```bash
curl http://localhost:5000/health
```

Response:
```json
{
  "status": "healthy",
  "service": "tax-ai-pipeline",
  "timestamp": "2026-02-25T09:15:30Z"
}
```

### Start Full Pipeline (Background)
```bash
curl -X POST http://localhost:5000/process
```

Response:
```json
{
  "status": "started",
  "message": "Processing job initiated."
}
```

### Check Processing Status
```bash
curl http://localhost:5000/status
```

Response:
```json
{
  "is_processing": false,
  "current_state": "idle",
  "last_run": "2026-02-25T09:15:00Z",
  "stats": {
    "processed": 42,
    "review": 8,
    "duplicates": 2,
    "failed": 1,
    "total": 53
  },
  "error": null
}
```

### Process Documents Only
```bash
curl -X POST http://localhost:5000/process/documents
```

### Process Books Only
```bash
curl -X POST http://localhost:5000/process/books
```

### Check S3 Bucket Status
```bash
curl http://localhost:5000/status/bucket
```

## Directory Structure

```
app/
├── main.py                          # FastAPI app & router registration
├── config.py                        # Settings & environment variables
├── dependencies.py                  # Dependency injection providers
│
├── routers/
│   ├── health.py                    # GET /health
│   ├── processing.py                # POST /process* endpoints
│   └── status.py                    # GET /status endpoints
│
└── services/
    ├── s3_service.py                # AWS S3 integration
    ├── extraction_service.py         # PDF/DOCX/TXT extraction
    ├── classification_service.py     # LLM classification (GPT-4o-mini)
    ├── pii_service.py               # PII redaction (regex + spaCy)
    ├── processing_service.py         # Main pipeline orchestration
    ├── csv_service.py               # CSV appending (atomic S3 handling)
    ├── validation_service.py         # Guardrail checks & confidence adjustment
    ├── logging_service.py            # JSON-lines logging
    ├── hashing_service.py            # SHA256 generation
    ├── text_normalization_service.py # Text preprocessing
    └── json_builder.py               # Structured JSON construction
```

## Output Files

### CSV Outputs
- `output/master_documents.csv` - All processed documents
- `output/master_books.csv` - All book chunks

### Logs
- `logs/processing.log` - JSON-lines audit log (structured)

### S3 Bucket Structure
```
s3://my-tax-bucket/
├── raw/
│   ├── unprocessed/       # New uploads go here
│   ├── documents/         # Sorted documents
│   ├── books/             # Sorted books
│   ├── others/            # Unsupported extensions
│   └── failed/            # Failed extractions
├── processed/             # Approved documents & books
├── review/                # Documents needing human review
└── output/
    ├── master_documents.csv
    └── master_books.csv
```

## Document Processing Flow

1. **Download** from S3
2. **Extract** text (PDF/DOCX/TXT)
3. **Normalize** whitespace & format
4. **Classify** with GPT-4o-mini (domain + sub_domain + confidence)
5. **Validate** with guardrails (keyword checks to reduce false positives)
6. **Redact** PII (regex + spaCy NER)
7. **Hash** SHA256 of clean text
8. **Duplicate check** against existing hashes
9. **Confidence gate** (≥85% → AUTO_APPROVED, else REVIEW)
10. **Build JSON** with full metadata
11. **Append CSV** atomically (download → local write → upload)
12. **Route file** to processed/ or review/
13. **Log** metrics (filename, hash, domain, confidence, duration)

## Book Processing Flow

1. **Download**
2. **Extract**
3. **Clean** (remove headers, footers, page numbers)
4. **Hash**
5. **Duplicate check**
6. **Chunk** (25k–30k characters per chunk)
7. **Build JSON** per chunk
8. **Append CSV** (atomic)
9. **Move** to processed/

## Configuration

Edit `.env` to adjust:

```bash
# Classification threshold for AUTO_APPROVED
CONFIDENCE_THRESHOLD=85

# Model used for classification
# (hardcoded to gpt-4o-mini, change in ClassificationService if needed)

# S3 bucket name
S3_BUCKET_NAME=my-tax-bucket

# API keys
OPENROUTER_API_KEY=...
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_REGION=us-east-1
```

## Monitoring

Check `logs/processing.log` for full audit trail:

```bash
tail -f logs/processing.log | jq '.'
```

Each entry includes:
- filename
- file_hash (SHA256)
- domain (GST, IT, TDS, ROC, OTHER)
- sub_domain (NOTICE, REPLY, FORM, etc.)
- classification_confidence (0-100)
- validation_adjusted_confidence (adjusted by guardrails)
- processing_status (AUTO_APPROVED or REVIEW)
- duration_ms
- timestamp
- error (if any)

## Troubleshooting

### Files stuck in "raw/failed/"
Check `logs/processing.log` for error messages. Common reasons:
- Text extraction failed (image-only PDF without OCR enabled)
- Text too short (< 50 characters)
- Unsupported file extension

### Classification not accurate
Check validation guardrails in `/status` response. If `validation_adjusted_confidence < classification_confidence`, domain keyword check reduced confidence.

### CSV file locked error
Close `output/master_documents.csv` or `output/master_books.csv` in Excel/viewer before re-running processing.

### S3 connection timeout
Verify AWS credentials in `.env` and S3 bucket exists and is accessible.

## Support

For issues or questions, refer to `REFACTOR_SUMMARY.md` for architectural details.
