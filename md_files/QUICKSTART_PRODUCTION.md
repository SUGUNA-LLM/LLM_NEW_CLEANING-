# Quick Start - Production-Grade Tax AI Pipeline

## Prerequisites
- Python 3.8+
- AWS credentials (AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY)
- Virtual environment activated

## Installation

### 1. Install Latest Dependencies
```bash
cd d:\1-c\tax-ai-pipeline
pip install -r requirements.txt
pip install python-multipart  # For file uploads
```

### 2. Download spaCy Language Model
```bash
python -m spacy download en_core_web_sm
```

## Running the Application

### Start FastAPI Server (Development)
```bash
python main.py
```

Server starts at: `http://localhost:5000`

### Start FastAPI Server (Production)
```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 5000 --workers 4
```

## Quick API Tests

### 1. Health Check
```bash
curl http://localhost:5000/health
```

### 2. View Dashboard
Open browser: `http://localhost:5000`

### 3. Upload a Document
1. Navigate to `http://localhost:5000/process/upload`
2. Select a file (PDF, DOCX, TXT, JSON)
3. Choose document type (Documents, Books, or Unclassified)
4. Submit

### 4. Monitor Progress
Navigate to `http://localhost:5000/process/progress` to see real-time status

### 5. Check Processing Status (API)
```bash
curl http://localhost:5000/status
```

Response:
```json
{
  "state": "running",
  "current_stage": "pii_redaction",
  "processed": 15,
  "duplicates": 2,
  "failed": 0,
  "total": 20,
  "error": null
}
```

## API Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/` | GET | Dashboard |
| `/health` | GET | Health check |
| `/status` | GET | Processing status |
| `/process` | POST | Trigger full pipeline |
| `/process/documents` | POST | Process documents only |
| `/process/books` | POST | Process books only |
| `/process/upload` | GET | File upload form |
| `/process/upload` | POST | Handle file upload |
| `/process/progress` | GET | Progress monitoring |
| `/static/styles.css` | GET | Stylesheet |
| `/static/script.js` | GET | Client script |

## PII Redaction Examples

The system detects and redacts:

### Automatically Detected:
- **Names**: "John Doe" → "(NAME)"
- **Email addresses**: "john@example.com" → "(EMAIL)"
- **Phone numbers**: "+91-9876543210" → "(PHONE)"
- **PAN**: "ABCDE1234F" → "(PAN)"
- **Aadhaar**: "1234 5678 9012" → "(AADHAAR)"
- **GSTIN**: "27AABTT5055K1Z0" → "(GSTIN)"
- **IFSC codes**: "SBIN0001234" → "(IFSC)"
- **Bank accounts**: "123456789012" → "(ACCOUNT)"
- **Pincodes**: "560001" → "(PINCODE)"
- **Addresses**: Full address blocks → "(ADDRESS_BLOCK)"

## Processing Pipeline Stages

When uploading a document, the pipeline automatically:
1. **Extract** text from file (PDF, DOCX, TXT, JSON)
2. **Normalize** text (cleanup, formatting)
3. **Classify** document (Documents vs Books)
4. **Validate** against rules
5. **Redact** PII (names, emails, phone numbers, etc.)
6. **Deduplicate** using content hashing
7. **Persist** to CSV output
8. **Log** all operations

Progress is visible in real-time on the progress page.

## Configuration

### Environment Variables
Set before running the server:

```bash
# AWS
export AWS_ACCESS_KEY_ID=your_key
export AWS_SECRET_ACCESS_KEY=your_secret
export AWS_REGION=us-east-1

# S3 Bucket
export S3_BUCKET=my-tax-bucket

# FastAPI
export ENVIRONMENT=production  # or 'development'
```

### S3 Paths
- Raw uploads: `s3://bucket_name/raw/documents/`
- Raw books: `s3://bucket_name/raw/books/`
- Processed: `s3://bucket_name/processed/`

## Output Files

### Local Directories
- **temp/**: Temporary uploaded files (safe to clean)
- **output/**: Final CSV reports
- **logs/**: Operation logs

### CSV Output Format
File: `output/master_documents.csv`

Columns:
- `file_name`: Original filename
- `document_type`: Classification result
- `validation_status`: Pass/Review/Fail
- `hash`: Content hash (for deduplication)
- `original_text`: Raw extracted text
- `clean_text`: PII-redacted text
- `entities_removed`: Count of redacted items
- `redaction_log`: JSON log of redactions
- `timestamp`: Processing timestamp
- `s3_path`: Path in S3 bucket
- `error_message`: If processing failed

## Troubleshooting

### "python-multipart not installed"
```bash
pip install python-multipart
```

### "spaCy model not found"
```bash
python -m spacy download en_core_web_sm
```

### "AWS credentials not configured"
Set environment variables or use AWS CLI:
```bash
aws configure
```

### "File upload fails to S3"
1. Check AWS credentials
2. Verify S3 bucket exists
3. Check IAM permissions (PutObject, GetObject)

### "Processing stuck on stage"
1. Check logs in `logs/` directory
2. Restart the server
3. Check S3 connectivity

## Performance Tuning

### For Large Documents
- Increase max upload size in `config.py`
- Adjust worker count: `--workers 4` (or more)
- Enable gzip compression

### For Many Documents
- Use batch processing
- Increase memory allocation: `--pool-size 20`
- Configure PostgreSQL for persistent state (future)

## Next Steps

1. **Configure S3**: Set bucket name in config
2. **Set AWS credentials**: Configure access keys
3. **Download spaCy model**: Run model download command
4. **Start server**: Run uvicorn command
5. **Test upload**: Use dashboard to upload sample files
6. **Monitor output**: Check CSV and logs

## Documentation Files

- `PRODUCTION_UPGRADE_COMPLETE.md` - Detailed architecture
- `QUICKSTART.md` - Original setup guide
- `REQUIREMENTS_COMPLIANCE.md` - Feature checklist
- `REFACTOR_SUMMARY.md` - Previous changes
- `COMPLETION_SUMMARY.md` - Completion details

## Support

For issues or questions:
1. Check the logs in `logs/` directory
2. Review `PRODUCTION_UPGRADE_COMPLETE.md` for architecture
3. Test individual services with Python scripts
4. Verify AWS S3 connectivity

---

**Status**: Production-Ready  
**Last Updated**: 2024  
**Version**: 2.0 (Production-Grade)
