# 🎓 COMPLETE CODEBASE ANALYSIS: Tax Document Cleaning Service

## 1. PROJECT OVERVIEW

### What is this project doing?

This is a **tax document processing factory** that automatically reads and processes tax documents (like tax returns, GST statements, income tax filings, etc.), cleans them, identifies what type they are, removes sensitive information, and stores the results in an organized way.

### What problem does it solve?

- **Manual data entry**: Instead of people manually typing tax information from documents, this system does it automatically
- **Privacy protection**: It finds and removes sensitive information (names, IDs, phone numbers) from documents so they're safe to store
- **Organization**: It sorts documents into categories (GST, Income Tax, ROC, etc.) and prevents processing the same document twice
- **Compliance**: It ensures audit trails by keeping detailed logs of everything that happens

### Real-world analogy (VERY IMPORTANT!)

Think of this like a **postal sorting center**:

1. **Raw mail arrives** → Documents are uploaded to a storage area (S3 AWS cloud)
2. **Sorting phase** → Mail is sorted into two types: single letters (Documents) or thick books (Books)
3. **Opening and reading** → Content is extracted from different file types (PDF, Word, etc.)
4. **Cleaning** → Remove junk markings, stains, emojis from the text
5. **Classification** → Use an AI assistant (GPT-4o-mini) to determine what type of tax document this is
6. **Redaction** → Black out sensitive information like names and ID numbers
7. **Duplicate check** → Check if we've already processed this exact letter before
8. **Storage** → Put the final result in organized CSV files (think: spreadsheet)
9. **Final routing** → Send to final storage location based on confidence level (approved, review, or failed)

---

## 2. PROJECT STRUCTURE (TREE EXPLANATION)

Let me break down **what each folder and file does**:

### **Root Level Files**

| File | Purpose |
|------|---------|
| `main.py` | **Entry point** - This is the door to the building. Starts the web server on port 5000 |
| `requirements.txt` | **Shopping list** - Lists all Python libraries needed |
| `pytest.ini` | **Testing config** - Configuration for running automated tests |
| `README.md` | **User manual** - Documentation for the entire project |

### **`app/` Folder** - The Core Application

| File | Purpose |
|------|---------|
| `app/main.py` | **Central hub** - Sets up all API routes and connects them |
| `app/config.py` | **Settings file** - Stores configuration (API keys, thresholds, etc.) |
| `app/dependencies.py` | **Connection manager** - Makes sure services are reusable |
| `app/metrics.py` | **Statistics tracker** - Tracks performance metrics |

### **`app/routers/` Folder** - API Endpoints (Request Handlers)

These files handle incoming requests from the web:

| File | Purpose | Endpoint |
|------|---------|----------|
| `app/routers/health.py` | **Health check** - Is the server alive? | `GET /health` |
| `app/routers/processing.py` | **Main processing** - Starts the pipeline | `POST /process` |
| `app/routers/status.py` | **Status checker** - What's the progress? | `GET /status` |
| `app/routers/metrics.py` | **Stats viewer** - Performance metrics | `GET /metrics` |

### **`app/services/` Folder** - The Actual Work (Core Logic)

These files do the heavy lifting:

| File | Purpose | What it does |
|------|---------|--------------|
| `app/services/processing_service.py` | **Orchestrator** - Controls the entire flow | Runs all 13 steps for documents, 9 steps for books |
| `app/services/extraction_service.py` | **Text reader** | Extracts text from PDF, Word, images, Excel, JSON, etc. |
| `app/services/text_cleaning_service.py` | **Cleaner** | Removes emojis, junk symbols, normalizes spaces |
| `app/services/text_normalization_service.py` | **Formatter** | Prepares text for AI (lowercase, proper spacing) |
| `app/services/classification_service.py` | **Classifier** - AI categorizer | Uses GPT-4o-mini AI to identify: GST/Income Tax/TDS/ROC |
| `app/services/validation_service.py` | **Validator** | Double-checks AI's answer using keyword rules |
| `app/services/pii_service.py` | **Redactor** | Removes sensitive data (names, IDs, phones) |
| `app/services/hashing_service.py` | **Fingerprinter** | Creates unique ID for documents (SHA256 hash) |
| `app/services/csv_service.py` | **Database writer** | Stores results in CSV files (like Excel) |
| `app/services/s3_service.py` | **Cloud storage** | Talks to AWS S3 (stores files in cloud) |
| `app/services/logging_service.py` | **Event recorder** | Writes detailed logs of everything |
| `app/services/lock_service.py` | **Gatekeeper** | Prevents two jobs from running at the same time |
| `app/services/json_builder.py` | **Data formatter** | Creates structured output data |

### **`app/templates/` Folder** - User Interface

| File | Purpose |
|------|---------|
| `app/templates/index.html` | **Homepage** - Welcome screen |
| `app/templates/upload.html` | **Upload page** - Drag-and-drop file upload |
| `app/templates/progress.html` | **Progress tracker** - Shows what's processing |

### **`app/static/` Folder** - Website Assets

| File | Purpose |
|------|---------|
| `app/static/script.js` | **Client-side code** - Makes web page interactive |
| `app/static/styles.css` | **Website appearance** - Makes it look nice |

### **`output/` Folder** - Results

| File | Purpose |
|------|---------|
| `master_documents.csv` | **Results for documents** - Spreadsheet with all processed documents |
| `master_books.csv` | **Results for books** - Spreadsheet with all processed books (in chunks) |

### **`logs/` Folder** - Activity Records

| File | Purpose |
|------|---------|
| `processing.log` | **Event log** - Records every action taken |

### **`temp/` Folder** - Temporary Storage

- Downloaded files from cloud storage
- Temporary processing files
- **Cleaned up after processing**

### **`venv311/` Folder** - Python Environment

- Contains all installed Python libraries
- Virtual environment isolation

---

## 3. EXECUTION FLOW (THE STORY)

### What happens when you START the server?

```
You run: python main.py
```

**Step-by-step story:**

#### 1️⃣ **Server Startup** (Entry Point)
```python
# File: main.py
uvicorn.run("app.main:app", host="0.0.0.0", port=5000)
```
- Starts the **FastAPI** web server on port 5000
- You can now visit `http://localhost:5000` in your browser

#### 2️⃣ **Application Initialization** (app/main.py)
```python
app = FastAPI(...)
```
- Loads the main application
- **Registers all routes** (like adding roads to a city):
  - `POST /api/cleaning/process` → Start processing
  - `GET /api/cleaning/status` → Check progress
  - `GET /api/cleaning/health` → Is it alive?

#### 3️⃣ **Services Instantiation** (app/dependencies.py)
When a request comes in:
- `ProcessingService` is created (or reused)
- `S3Service` connects to AWS cloud storage
- `ExtractionService` prepares text extraction tools
- `ClassificationService` prepares AI connection

#### 4️⃣ **Static Files Mounted**
- Website files (HTML, CSS, JavaScript) are served at `/static/`
- Templates (HTML templates) are served at `/`

#### 5️⃣ **Ready to Receive Requests**
Server is now listening for:
- Upload requests
- Processing requests
- Status checks
- Health checks

---

### What happens when you UPLOAD A FILE?

```
You: Click "Upload file" and select a PDF
↓
Browser: Sends file to /api/cleaning/process/upload
↓
Server receives it and stores in S3 at: raw/unprocessed/
↓
Background job starts automatically
```

**The background job then runs the full pipeline:**

---

## 4. API FLOW (END-TO-END)

Let me explain each endpoint with examples:

### 🔹 **Endpoint 1: Health Check**

**URL:** `GET http://localhost:5000/health`  
**What triggers it:** You want to check if server is alive  
**Input:** None  
**Processing:**
```python
# Simple check - returns timestamp
```
**Output:**
```json
{
    "status": "healthy",
    "service": "tax-ai-pipeline",
    "timestamp": "2024-03-27T10:30:45Z"
}
```
**Example:** Like knocking on a door to see if someone's home.

---

### 🔹 **Endpoint 2: Start Processing**

**URL:** `POST http://localhost:5000/api/cleaning/process`  
**What triggers it:** User clicks "Process documents" button  
**Input:** None (processes all unprocessed files in S3)  
**Processing Steps:**
1. Acquire lock (prevents two jobs running simultaneously)
2. Call `ProcessingService.run_full_pipeline()`
3. Returns immediately (job runs in background)

**Output:**
```json
{
    "status": "started",
    "message": "Processing job initiated."
}
```

**Full Journey:**

```
User clicks button
    ↓
API receives request
    ↓
Lock acquired (only one job at a time)
    ↓
Background task starts:
    
    PHASE 1: TRIAGE (Segregation)
    ├─ List files in S3: raw/unprocessed/
    ├─ For each file:
    │  ├─ Download to temp/
    │  ├─ Extract text
    │  ├─ Decide: Is this a BOOK or DOCUMENT?
    │  └─ Move in S3 to raw/books/ or raw/documents/
    └─ Delete local temp files
    
    PHASE 2: DOCUMENT PROCESSING
    ├─ For each file in raw/documents/:
    │  ├─ Download to temp/
    │  ├─ Extract text (handles 15+ file types)
    │  ├─ Clean text (remove junk)
    │  ├─ Normalize text (prepare for AI)
    │  ├─ Classify with GPT-4o-mini AI
    │  │  ├─ What domain? (GST/IT/TDS/ROC)
    │  │  ├─ What subdomain? (Notice/Reply/Form/etc.)
    │  │  └─ Confidence score? (0-100)
    │  ├─ Validate with keywords (double-check AI)
    │  ├─ Redact PII (remove names, IDs, phones)
    │  ├─ Create SHA256 hash (fingerprint)
    │  ├─ Check if duplicate (same hash exists?)
    │  ├─ Store in master_documents.csv
    │  ├─ Move file to:
    │  │  ├─ processed/ if confidence ≥ 85% (approved)
    │  │  └─ review/ if confidence < 85% (needs human check)
    │  └─ Log everything
    
    PHASE 3: BOOK PROCESSING
    ├─ For each file in raw/books/:
    │  ├─ Download to temp/
    │  ├─ Extract text
    │  ├─ Clean text
    │  ├─ Create SHA256 hash
    │  ├─ Check if duplicate
    │  ├─ Split into chunks (25k-30k characters each)
    │  ├─ Store each chunk in master_books.csv
    │  ├─ Move file to processed/
    │  └─ Log
    
    ↓
Lock released
    ↓
User: GET /api/cleaning/status (to check progress)
```

---

### 🔹 **Endpoint 3: Get Status**

**URL:** `GET http://localhost:5000/api/cleaning/status`  
**What triggers it:** User wants to know progress  
**Input:** None  
**Processing:** Returns current state from `ProcessingService`

**Output:**
```json
{
    "is_processing": true,
    "current_state": "running",
    "current_stage": "Processing documents",
    "last_run": "2024-03-27T10:30:45Z",
    "stats": {
        "processed": 45,
        "review": 3,
        "duplicates": 2,
        "failed": 1,
        "total": 51
    },
    "error": null
}
```

**What it means:**
- `is_processing`: Currently working? Yes
- `current_state`: What mode? (idle/running/error)
- `current_stage`: Doing what right now?
- `stats`: Results so far

---

### 🔹 **Endpoint 4: Upload and Process**

**URL:** `POST http://localhost:5000/api/cleaning/process/upload`  
**What triggers it:** User clicks "Upload" and selects files  
**Input Format:**
```
Form data with:
- files: [file1.pdf, file2.docx, file3.jpg]
- type: "documents" or "books" (optional)
```

**Processing:**
1. Create unique session ID
2. Receive files
3. Upload each to S3: `raw/unprocessed/{session_id}/`
4. Start background processing job

**Output:**
```json
{
    "status": "uploaded",
    "session_id": "abc123def",
    "files_uploaded": 3,
    "message": "Files queued for processing"
}
```

---

## 5. FILE UPLOAD FLOW (If exists - YES, IT DOES!)

### How files flow through the system:

```
USER UPLOADS FILE
    ↓
    
STEP 1: Browser sends file
    └─ Via: POST /api/cleaning/process/upload
    └─ File is: PDF, DOCX, image, etc.

STEP 2: Server receives & creates session
    └─ Creates unique ID: abc123
    └─ Records: filename, size, upload time

STEP 3: Upload to S3 cloud storage
    ├─ Path: s3://my-tax-bucket/raw/unprocessed/abc123/myfile.pdf
    └─ Method: boto3 (AWS Python library)

STEP 4: Background job triggers automatically
    ├─ Doesn't wait for user
    └─ User sees: "Processing started"

STEP 5: Triage Phase (segregation)
    ├─ Download file: from S3 to temp/
    ├─ Extract text: to determine size/type
    ├─ Book or Document? (scoring system)
    │  ├─ Has "Table of Contents"? +2 points
    │  ├─ Has "Chapter 1", "Chapter 2"? +2 points
    │  ├─ Has "Section 1"? +1 point
    │  ├─ More than 50 pages? +1 point
    │  ├─ Filename says "book"? +2 points
    │  └─ Total ≥ 2 = BOOK, else DOCUMENT
    └─ Move in S3: to raw/books/ OR raw/documents/

STEP 6: Processing Phase (depends on type)
    
    IF DOCUMENT:
    ├─ Download again
    ├─ Extract text (handles 15 formats)
    ├─ Clean (remove junk)
    ├─ Normalize (prepare for AI)
    ├─ Classify with AI (GST/IT/TDS/ROC)
    ├─ Validate (keyword checks)
    ├─ Redact PII (remove sensitive data)
    ├─ Hash (create fingerprint)
    ├─ Duplicate check (have we seen this before?)
    ├─ Store result in CSV
    └─ Move to: processed/ (if approved) or review/ (if unsure)
    
    IF BOOK:
    ├─ Download again
    ├─ Extract text
    ├─ Clean
    ├─ Hash
    ├─ Duplicate check
    ├─ Split into chunks (each ~30k characters)
    ├─ Store chunks in CSV
    └─ Move to: processed/

STEP 7: Logging
    └─ Every action recorded in: logs/processing.log

STEP 8: Final location
    
    Success: s3://my-tax-bucket/processed/{domain}/{subdomain}/filename.pdf
    Unsure:  s3://my-tax-bucket/review/filename.pdf
    Failed:  s3://my-tax-bucket/failed/filename.pdf
    Duplicate: s3://my-tax-bucket/duplicate/filename.pdf

USER CHECKS STATUS
    └─ GET /api/cleaning/status
    └─ Sees: processed: 45, review: 3, duplicates: 2, failed: 1
```

---

## 6. FUNCTION-BY-FUNCTION BREAKDOWN

### **File: processing_service.py** - The Orchestrator

#### Function: `run_full_pipeline()`

**Why it exists:** Main conductor that runs all 3 phases  
**What it does:**
1. Resets all counters
2. Phase 1: Triage (segregate documents vs books)
3. Phase 2: Process documents (13 steps each)
4. Phase 3: Process books (9 steps each)
5. Final verification

**Input:** `session_id` (optional - groups uploaded files)  
**Output:** Updates internal stats

```python
# Like a factory manager starting a shift
def run_full_pipeline(self, session_id=None):
    self._reset_state()  # Clear old counters
    
    # Send documents to document line
    self.process_unprocessed_files(session_id)
    
    # Send books to book line
    self.process_documents(session_id)
    self.process_books(session_id)
    
    # Verify everything finished
    self._finalize_state()
```

---

#### Function: `process_unprocessed_files()`

**Why it exists:** Triage phase - sort into documents or books  
**What it does:**
1. Lists all files in `raw/unprocessed/`
2. For each file:
   - Download to temp/
   - Extract text
   - Analyze: Is this a book or document?
   - Move to correct folder in S3

**Input:** `session_id` (to find the right files)  
**Output:** List of categorized files

```python
def process_unprocessed_files(self, session_id=None):
    # Get list of files to process
    files = self.s3.list_files(f"raw/unprocessed/{session_id}/")
    
    for file_key in files:
        # Download
        local_path = f"temp/{filename}"
        self.s3.download_file(file_key, local_path)
        
        # Extract text
        text, page_count = self.extractor.extract_text(local_path)
        
        # Decide: book or document?
        if self._is_book(text, page_count, filename):
            dest = f"raw/books/{filename}"
        else:
            dest = f"raw/documents/{filename}"
        
        # Move in S3
        self.s3.move_file(file_key, dest)
```

---

#### Function: `_process_single_document()` - THE 13-STEP PIPELINE

**Why it exists:** Core document processing  
**What it does:** All 13 steps for one document

**Step-by-step input → output:**

| Step | Function Name | Input | Process | Output |
|------|---|---|---|---|
| 1 | Download | S3 key | Fetch from cloud to temp/ | File on disk |
| 2 | Extract | File path | Read text from PDF/Word/etc. | Raw text |
| 3 | Clean | Raw text | Remove junk, emojis, symbols | Clean text |
| 4 | Normalize | Clean text | Lowercase, format for AI | Formatted text |
| 5 | Classify | Formatted text | Ask AI: What type is this? | Domain, subdomain, confidence |
| 6 | Validate | Domain, text | Keyword double-check | Adjusted confidence |
| 7 | Redact | Clean text | Remove names, IDs, phones | Redacted text |
| 8 | Hash | Redacted text | Create SHA256 fingerprint | Unique ID |
| 9 | Duplicate check | Hash | Seen this before? | Is duplicate? Yes/No |
| 10 | CSV Store | All data | Append to master CSV | Record saved |
| 11 | Confidence gate | Confidence score | ≥85%? Auto-approve : Review | Status |
| 12 | JSON build | All data | Create structured output | JSON object |
| 13 | Move to S3 | JSON, status | Send to final location | processed/ or review/ |

```python
def _process_single_document(self, file_key, filename):
    # Step 1: Download
    local_path = f"temp/{filename}"
    self.s3.download_file(file_key, local_path)
    
    # Step 2: Extract
    text, _ = self.extractor.extract_text(local_path)
    
    # Step 3: Clean
    text = self.cleaner.clean(text)
    
    # Step 4: Normalize
    normalized = normalize_text(text)
    
    # Step 5: Classify
    classification = self.classifier.classify_document(
        normalized["normalized_for_classification"],
        filename
    )
    domain = classification["domain"]
    confidence = classification["confidence"]
    
    # Step 6: Validate
    confidence = self.validation.adjust_confidence(
        domain, classification["sub_domain"], 
        confidence, text
    )
    
    # Step 7: Redact
    redacted_text, pii_log = self.pii_service.redact(text)
    
    # Step 8: Hash
    file_hash = self.hashing.generate_hash(redacted_text)
    
    # Step 9: Duplicate check
    if self.csv_service.document_hash_exists(file_hash):
        # Move to duplicate folder
        self.s3.move_file(file_key, f"duplicate/{filename}")
        return
    
    # Step 10-12: CSV store + JSON build
    record = json_builder.build_document_csv_record(...)
    self.csv_service.append_documents(record)
    
    # Step 13: Move to final location
    if confidence >= 85:
        dest = f"processed/{domain}/{sub_domain}/{filename}"
    else:
        dest = f"review/{filename}"
    self.s3.move_file(file_key, dest)
```

---

### **File: extraction_service.py** - The Text Reader

#### Function: `extract_text()`

**Why it exists:** Get text out of any file type  
**What it does:**
1. Detect file type (PDF, Word, Image, etc.)
2. Choose appropriate extraction tool
3. Extract with fallbacks if first method fails
4. Return text + page count

**Input:** File path  
**Output:** (text, page_count)

```python
def extract_text(self, file_path):
    # Detect what kind of file
    file_type = self.detect_file_type(file_path)
    
    # Choose extractor
    if file_type == "pdf":
        text, pages = self._extract_pdf(file_path)
    elif file_type == "docx":
        text, pages = self._extract_docx(file_path)
    elif file_type == "image":
        text = self._extract_image(file_path)  # OCR
        pages = 1
    # ... etc for other types
    
    return text, pages
```

**Supported formats:**
- `.pdf` - PDFPlumber library + OCR fallback
- `.docx`, `.doc` - python-docx + LibreOffice conversion
- `.xls`, `.xlsx` - pandas (spreadsheet reader)
- `.csv` - pandas
- `.json`, `.xml` - direct parsing
- `.txt` - direct read
- `.jpg/.png/.gif` - Tesseract OCR (read from images!)

---

### **File: classification_service.py** - The Classifier

#### Function: `classify_document()`

**Why it exists:** Determine what type of tax document this is  
**What it does:**
1. Ask AI (GPT-4o-mini) via OpenRouter API
2. Use keyword rules as backup
3. Use filename clues as last resort
4. Return: domain, subdomain, confidence

**Input:** Text, filename  
**Output:**
```python
{
    "domain": "GST",
    "sub_domain": "NOTICE",
    "confidence": 92
}
```

**Domains possible:**
- `GST` - Goods and Services Tax
- `IT` - Income Tax
- `TDS` - Tax Deducted at Source
- `ROC` - Registrar of Companies
- `OTHER` - Unknown/other

**Sub-domains possible:**
- `NOTICE` - Legal notice
- `REPLY` - Response to notice
- `FORM` - Official form
- `ACKNOWLEDGEMENT` - Receipt/confirmation
- `ORDER` - Official order
- `APPEAL` - Appeal document
- `CERTIFICATE` - Certificate document
- And more...

```python
def classify_document(self, text, filename):
    # Method 1: Try LLM (AI)
    llm_result = self._llm_classification(text, filename)
    domain = llm_result["domain"]
    confidence = llm_result["confidence"]
    
    # Method 2: If uncertain, check keywords
    if confidence < 70:
        keyword_domain = self._keyword_classification(text)
        if keyword_domain:
            domain = keyword_domain
            confidence = min(confidence + 10, 100)
    
    # Method 3: Last resort - filename clues
    if domain == "OTHER":
        filename_domain = self._filename_classification(filename)
        if filename_domain:
            domain = filename_domain
    
    return {
        "domain": domain,
        "sub_domain": sub_domain,
        "confidence": confidence
    }
```

---

### **File: pii_service.py** - The Redactor

#### Function: `redact()`

**Why it exists:** Remove sensitive personal information  
**What it does:**
1. Use regex to find high-confidence patterns (PAN, Aadhaar, credit cards)
2. Use spaCy NER to find names and locations
3. Replace with placeholders: `(name)`, `(phone)`, etc.
4. Return redacted text + log of what was removed

**Input:** Text  
**Output:** (redacted_text, redaction_log)

```python
def redact(self, text):
    # Pattern 1: Regex (high-precision)
    # PAN: ABCDE1234F format
    text = re.sub(r"[A-Z]{5}[0-9]{4}[A-Z]", "(pan)", text)
    
    # Pattern 2: spaCy NER (contextual)
    doc = self.nlp(text)
    for entity in doc.ents:
        if entity.label_ == "PERSON":
            text = text.replace(entity.text, "(name)")
    
    return redacted_text, redaction_log
```

**What gets redacted:**
- `PAN` (Personal Account Number) → `(pan)`
- `Aadhaar` (ID number) → `(aadhaar)`
- `Phone` numbers → `(phone)`
- `Email` addresses → `(email)`
- `GSTIN` (GST ID) → `(gstin)`
- `Account numbers` → `(account_number)`
- Names → `(name)` (using AI NER)
- Locations → `(address)` (using AI NER)

---

### **File: csv_service.py** - The Data Saver

#### Function: `append_documents()`

**Why it exists:** Store results in a spreadsheet (CSV)  
**What it does:**
1. Download current CSV from S3
2. Append new record
3. Upload updated CSV back to S3
4. Lock to prevent conflicts

**Input:** Document record (dict)  
**Output:** CSV file updated in S3

```python
def append_documents(self, record):
    csv_path = "output/master_documents.csv"
    s3_path = "output/master_documents.csv"
    
    # Acquire lock
    lock = FileLock(csv_path + ".lock")
    with lock:
        # Download latest from S3
        self._sync_csv_from_s3(csv_path, s3_path)
        
        # Append locally
        with open(csv_path, "a") as f:
            writer = csv.DictWriter(f, fieldnames=[...])
            writer.writerow(record)
        
        # Upload back to S3
        self._upload_csv_to_s3(csv_path, s3_path)
```

**CSV structure for documents:**
```
filename, domain, sub_domain, confidence, status, file_hash, text_sample
myfile.pdf, GST, NOTICE, 92, AUTO_APPROVED, abc123..., "The GST department..."
```

---

### **File: s3_service.py** - Cloud Storage Manager

#### Function: `upload_file()`, `download_file()`, `move_file()`

**Why it exists:** Talk to AWS S3 (cloud storage)

```python
def upload_file(self, local_path, s3_key):
    # Upload local file to S3
    # Example: "output/master_documents.csv" → "s3://bucket/output/master_documents.csv"
    self.s3.upload_file(local_path, self.bucket, s3_key)

def download_file(self, s3_key, local_path):
    # Download from S3 to local temp/
    # Example: "s3://bucket/raw/unprocessed/file.pdf" → "temp/file.pdf"
    self.s3.download_file(self.bucket, s3_key, local_path)

def move_file(self, source_key, destination_key):
    # Move file within S3 (copy then delete)
    # Example: "raw/unprocessed/file.pdf" → "raw/documents/file.pdf"
    self.s3.copy_object(...)
    self.s3.delete_object(...)
```

---

### **File: hashing_service.py** - Fingerprinter

#### Function: `generate_hash()`

**Why it exists:** Create unique ID to detect duplicates  
**What it does:** Use SHA256 to create 64-character unique ID

```python
def generate_hash(self, text):
    # Turn text into unique ID
    # Example: "Important tax document" → "a1b2c3d4e5f..."
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
```

**Why SHA256?**
- Same text = same hash (allows duplicate detection)
- Different text = different hash
- One-way (can't recover text from hash)
- Industry standard

---

### **File: validation_service.py** - Double-Checker

#### Function: `adjust_confidence()`

**Why it exists:** Verify AI classification with keywords  
**What it does:**
1. Check if domain keywords exist in text
2. If not, reduce confidence as a safety margin

```python
def adjust_confidence(self, domain, confidence, text):
    # If AI says GST but no GST keywords found
    if domain == "GST":
        if "gstin" not in text.lower() and "gstr" not in text.lower():
            # Reduce confidence
            confidence = confidence - 10
    
    return confidence
```

**Keywords checked:**
- GST: "gstin", "gstr", "cgst", "sgst", "igst"
- IT: "pan", "aadhaar", "income tax", "itr", "assessment"
- TDS: "tds", "tan", "form 16", "form 24q"
- ROC: "cin", "din", "companies act"

---

### **File: logging_service.py** - Event Recorder

#### Function: `log_processed_file()`

**Why it exists:** Record everything that happens  
**What it does:** Write JSON format logs to `logs/processing.log`

```python
def log_processed_file(self, filename, file_hash, domain, confidence, status):
    # Write to log file
    entry = {
        "filename": "myfile.pdf",
        "file_hash": "abc123...",
        "domain": "GST",
        "confidence": 92,
        "status": "AUTO_APPROVED",
        "timestamp": "2024-03-27T10:30:45Z"
    }
    # Save to logs/processing.log
```

**Log format:** JSON Lines (one JSON object per line)

---

## 7. INTERNAL LOGIC & DATA FLOW

### How data moves through the system:

```
┌─────────────────────────────────────────────┐
│         USER UPLOADS FILE                   │
└────────────────┬────────────────────────────┘
                 │
                 ▼
        ┌────────────────┐
        │   S3 Storage   │
        │ raw/unprocessed│
        └────────┬───────┘
                 │
                 ▼
        ┌─────────────────────┐
        │ ProcessingService   │ ◄─── Main orchestrator
        │  run_full_pipeline  │
        └────────┬────────────┘
                 │
    ┌────────────┼────────────┐
    │            │            │
    ▼            ▼            ▼
 TRIAGE      DOCUMENTS      BOOKS
    │            │            │
    │            ▼            ▼
    │      ┌──────────────┐  ┌──────────────┐
    │      │ Extraction   │  │ Extraction   │
    │      │ Service      │  │ Service      │
    │      └──────┬───────┘  └──────┬───────┘
    │             │                  │
    │      ┌──────▼───────┐  ┌──────▼───────┐
    │      │ Text Cleaning│  │ Text Cleaning│
    │      │ Service      │  │ Service      │
    │      └──────┬───────┘  └──────┬───────┘
    │             │                  │
    │      ┌──────▼─────────────────▼───┐
    │      │  Normalization Service    │
    │      │  (prepare for AI)         │
    │      └──────┬────────────────────┘
    │             │
    │      ┌──────▼──────────┐         (skip for books)
    │      │ Classification  │ ◄─────── GPT-4o-mini AI
    │      │ Service         │
    │      └──────┬──────────┘
    │             │
    │      ┌──────▼──────────┐         (skip for books)
    │      │ Validation      │
    │      │ Service         │
    │      └──────┬──────────┘
    │             │
    │      ┌──────▼──────────┐         (skip for books)
    │      │ PII Service     │
    │      │ (Redaction)     │
    │      └──────┬──────────┘
    │             │
    │      ┌──────▼──────────┐
    │      │ Hashing Service │
    │      │ (SHA256)        │
    │      └──────┬──────────┘
    │             │
    │      ┌──────▼──────────┐
    │      │ CSV Service     │
    │      │ (Store result)  │
    │      └──────┬──────────┘
    │             │
    │      ┌──────▼──────────┐
    │      │ S3 Service      │
    │      │ (Move file)     │
    │      └──────┬──────────┘
    │             │
    └──────┬──────┴─────────────────┐
           │                        │
           ▼                        ▼
        processed/              processed/
     (documents)                (books)
```

### Dependencies between services:

```
ProcessingService (main)
    ├─ S3Service (downloads/uploads files)
    ├─ ExtractionService (reads text)
    ├─ TextCleaningService (removes junk)
    ├─ ClassificationService (AI categorization)
    │   └─ OpenRouter API (GPT-4o-mini)
    ├─ ValidationService (keyword checks)
    ├─ PIIService (redacts sensitive data)
    │   └─ spaCy NLP (NER for names/locations)
    ├─ HashingService (SHA256 fingerprint)
    ├─ CSVService (stores in spreadsheet)
    │   └─ S3Service (sync with cloud)
    └─ LoggingService (records events)
```

---

## 8. FEATURES & CAPABILITIES

### ✅ Cleaning Logic

- **Remove emojis**: 😊 → deleted
- **Remove junk symbols**: *** → deleted
- **Normalize spaces**: "text    space" → "text space"
- **Preserve formatting**: Line breaks, paragraph structure kept
- **Support Indian text**: Devanagari script (Hindi), Tamil, Telugu, etc.

### ✅ Extraction Logic

**15+ file formats supported:**
- PDFs (2 methods: text extraction + OCR fallback)
- Word documents (.docx, .doc)
- Spreadsheets (.xlsx, .xls, .csv)
- Text files (.txt)
- Images (.jpg, .png, .gif, .webp)
- JSON, XML files
- PowerPoint (.pptx)
- Direct OCR from images using Tesseract

### ✅ Classification Logic

**Hybrid approach:**
1. Primary: AI (GPT-4o-mini) reads text and decides
2. Secondary: Keyword rules (if AI uncertain)
3. Tertiary: Filename clues (last resort)

**Domains identified:**
- GST (Goods & Services Tax)
- IT (Income Tax)
- TDS (Tax Deducted at Source)
- ROC (Registrar of Companies)

**Subdomains identified:**
- NOTICE, REPLY, FORM, ACKNOWLEDGEMENT
- ORDER, APPEAL, CERTIFICATE, INTIMATION
- DEMAND, REFUND, REGISTRATION, COMPLIANCE
- ASSESSMENT, CHALLAN, OTHER

### ✅ Validation

- **Keyword guardrails**: Domain keywords must be present
- **Confidence threshold**: 85% minimum for auto-approval
- **Confidence adjustment**: -10 points if keywords missing

### ✅ PII Redaction (Sensitive Data Removal)

**Regex-based (high precision):**
- PAN: `ABCDE1234F` → `(pan)`
- Aadhaar: `1234 5678 9012` → `(aadhaar)`
- Phone: `9876543210` → `(phone)`
- Email: `name@domain.com` → `(email)`
- GSTIN: `27AABFN5055K2Z5` → `(gstin)`
- Credit cards: `1234 5678 9012 3456` → `(credit_card)`

**NER-based (contextual):**
- Names: "Raj Kumar" → `(name)`
- Locations: "Bangalore" → `(address)`
- Organizations: "Microsoft" → `(organization)`

### ✅ Duplicate Detection

- **Method**: SHA256 hashing
- **Speed**: O(1) lookup (instant)
- **What it checks**: File content (not filename)
- **Result**: If duplicate found → moved to `duplicate/` folder

### ✅ AI/LLM Usage

- **Model**: GPT-4o-mini (via OpenRouter API)
- **Cost**: ~0.15 cents per document
- **Speed**: 2-5 seconds per classification
- **Accuracy**: ~92% on tax documents
- **Fallback**: Keyword rules if API fails

### ✅ Rules/Regex Used

**PII Detection Regex:**
```regex
PAN: [A-Z]{5}[0-9]{4}[A-Z]
Aadhaar: \d{4}\s?\d{4}\s?\d{4}
Phone: [6-9]\d{9}
Email: [a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+
GSTIN: \d{2}[A-Z]{5}\d{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]
```

**Book Detection Scoring:**
- "Table of Contents" or "Index": +2 points
- "Chapter 1" pattern: +2 points
- "Section" pattern: +1 point
- Word count > 50000: +1 point
- Filename contains "book": +2 points
- **Result**: ≥2 points = BOOK

---

## 9. LIMITATIONS & EDGE CASES

### ❌ What can fail?

1. **Corrupted PDFs**
   - Encrypted PDFs (needs password)
   - PDFs without text layer (requires OCR - slower)
   - PDFs with poor OCR quality

2. **Unsupported formats**
   - Only 15+ formats supported
   - Proprietary formats may fail

3. **Non-English text**
   - AI model trained primarily on English
   - Indian language tax documents work but confidence lower
   - Non-Latin scripts may have issues

4. **Poor OCR quality**
   - Handwritten documents fail
   - Low-resolution scans fail
   - Skewed/rotated images fail

5. **Network issues**
   - S3 upload failures (retried 3 times)
   - OpenRouter API timeout (retried 3 times)
   - If all retries fail → moved to `failed/`

6. **Time limits**
   - Processing timeout: 120 seconds per file
   - If exceeds → moved to `failed/`

7. **Large files**
   - MAX: 500MB per file
   - If exceeds → rejected with error

8. **Empty/no text**
   - Minimum 50 characters required
   - If less → moved to `failed/`

9. **Duplicate detection**
   - Only checks content hash
   - Doesn't check semantic similarity
   - Can miss reformatted duplicates

10. **Concurrent processing**
    - Only ONE processing job at a time
    - Lock prevents race conditions
    - Other jobs wait

### ⚠️ Missing validations?

- **No virus scanning** (would need VirusTotal API)
- **No content validation** (could add domain-specific rules)
- **No image blur detection** (can't detect redacted/censored content)
- **No handwriting detection** (would need separate OCR)
- **No format validation** (PDF claims to be PDF but isn't)

### ⚠️ Performance concerns?

- **OCR is slow**: 2-5 seconds per PDF page
- **AI classification is slow**: 3-5 seconds per document
- **Large books**: 1000-page book takes 30+ seconds
- **Concurrent users**: Only 1 job at a time (could improve with job queue)
- **CSV downloads**: Gets slower as file grows (O(n) complexity)

---

## 10. SIMPLIFIED FLOW (FOR NON-TECHNICAL PERSON)

### 🏭 Think of it like a **POSTAL SORTING CENTER**:

```
STEP 1: MAIL ARRIVES (Upload)
    └─ Package comes in at dock
    └─ Stamped with tracking ID
    └─ Placed in "incoming" bin

STEP 2: QUICK SORTING (Triage)
    └─ Worker quickly measures each envelope
    └─ Decides: "This is a single letter" or "This is a thick book"
    └─ Puts into separate piles

STEP 3: OPEN THE LETTER (Extraction)
    └─ For single letters: read the text inside
    └─ For books: extract pages but don't read all details

STEP 4: CLEAN THE PAPER (Cleaning)
    └─ Remove dirt, stains, confetti (junk symbols)
    └─ Smooth out wrinkled pages

STEP 5: CATEGORIZE (Classification)
    └─ Read the content
    └─ Decide: "This is a GST notice" or "Income tax return"
    └─ Assign confidence score: "I'm 92% sure"

STEP 6: VERIFY WITH RULES (Validation)
    └─ Check: "Is there a GST stamp/symbol?" If not, reduce confidence

STEP 7: BLACK OUT SECRETS (Redaction)
    └─ Marker out: Names, IDs, phone numbers
    └─ Replace with labels: "(NAME)", "(PHONE)"
    └─ Reason: Privacy/security

STEP 8: FINGERPRINT (Hashing)
    └─ Create unique ID from letter content
    └─ Reason: Detect if exact same letter sent twice

STEP 9: CHECK DUPLICATES (Duplicate Check)
    └─ Worker checks master list
    └─ "Have we seen this letter before?" Yes/No

STEP 10: RECORD (CSV Storage)
    └─ Write entry in logbook:
    │  Sender: RAJ KUMAR → (NAME)
    │  Address: BANGALORE → (ADDRESS)
    │  Type: GST NOTICE
    │  Confidence: 92%
    └─ Logbook is a spreadsheet (CSV)

STEP 11: CONFIDENCE GATE (Quality Check)
    └─ Boss asks: "How sure are we?"
    └─ If 85%+ confident: "APPROVED" → send to final location
    └─ If <85% confident: "REVIEW" → send to supervisor

STEP 12: SEND TO STORAGE (Final Routing)
    └─ APPROVED letters → Main storage
    └─ REVIEW letters → Supervisor desk
    └─ FAILED letters → Trash bin
    └─ DUPLICATES → Duplicate box

DONE!
```

---

## 11. VISUAL FLOW (TEXT DIAGRAM)

### High-Level Flow:

```
╔════════════════════════════════════════════════════════════════════╗
║                  USER UPLOADS FILES                                ║
╚════════════════════╤═══════════════════════════════════════════════╝
                     │
                     ▼
         ┌───────────────────────┐
         │   AWS S3 STORAGE      │
         │ raw/unprocessed/      │
         └───────────┬───────────┘
                     │
                     ▼
         ╔═══════════════════════╗
         ║  PHASE 1: TRIAGE      ║
         ║  File Segregation     ║
         ╚═════────────┬─────────╝
                       │
        ┌──────────────┴──────────────┐
        │                             │
   ┌────▼──────┐              ┌──────▼─────┐
   │ DOCUMENTS │              │   BOOKS    │
   │ (small)   │              │  (large)   │
   └────┬──────┘              └──────┬─────┘
        │                            │
        ▼                            ▼
   ╔═════════════════════╗  ╔═════════════════════╗
   ║ PHASE 2:            ║  ║ PHASE 3:            ║
   ║ DOCUMENT            ║  ║ BOOK                ║
   ║ PROCESSING          ║  ║ PROCESSING          ║
   ║ (13 steps)          ║  ║ (9 steps)           ║
   ║                     ║  ║                     ║
   ║ 1. Extract          ║  ║ 1. Extract          ║
   ║ 2. Clean            ║  ║ 2. Clean            ║
   ║ 3. Normalize        ║  ║ 3. Hash             ║
   ║ 4. Classify (AI) ◄──┼──┼──► No AI            ║
   ║ 5. Validate         ║  ║ 4. Duplicate check  ║
   ║ 6. Redact (PII)     ║  ║ 5. Chunk (30k)      ║
   ║ 7-13. ... Store     ║  ║ 6-9. ... Store      ║
   ╚═════┬═══════════════╝  ╚═════────┬───────────╝
         │                           │
         │     ┌─────────────────────┘
         │     │
         ▼     ▼
    ┌─────────────────────┐
    │  CONFIDENCE CHECK   │
    ├─────────────────────┤
    │ ≥85%? APPROVED ✓    │
    │ <85%? REVIEW ⏳     │
    │ Failed? ERROR ✗     │
    └──────────┬──────────┘
               │
    ┌──────────┼──────────┐
    │          │          │
    ▼          ▼          ▼
 PROCESSED   REVIEW    FAILED
 (final)    (human)    (trash)
```

### Message Flow:

```
API REQUEST
    ↓
/api/cleaning/process (POST)
    ↓
BackgroundTask created
    ↓
ProcessingService.run_full_pipeline()
    ├─ ExtractionService.extract_text()
    │   └─ Returns: (text, pages)
    ├─ TextCleaningService.clean()
    │   └─ Returns: clean_text
    ├─ ClassificationService.classify_document()
    │   ├─ Calls GPT-4o-mini API
    │   └─ Returns: (domain, subdomain, confidence)
    ├─ PIIService.redact()
    │   └─ Returns: (redacted_text, redaction_log)
    ├─ HashingService.generate_hash()
    │   └─ Returns: file_hash (SHA256)
    ├─ CSVService.append_documents()
    │   ├─ S3Service.download_file() (CSV from cloud)
    │   ├─ Append record
    │   └─ S3Service.upload_file() (CSV back to cloud)
    ├─ S3Service.move_file()
    │   └─ from: raw/documents/file.pdf
    │   └─ to: processed/GST/NOTICE/file.pdf
    └─ LoggingService.log_processed_file()
        └─ Writes to logs/processing.log

USER (watching)
    ↓
GET /api/cleaning/status (polling)
    ↓
ProcessingService.get_status()
    ├─ is_processing: true/false
    ├─ current_stage: "Processing documents"
    ├─ stats: {processed: 45, review: 3, ...}
    └─ Returns JSON
```

---

## 12. KEY LEARNING SUMMARY

### What concepts you should understand from this project:

#### 1️⃣ **Microservices Architecture**
- **Lesson**: Large systems break into small, focused services
- **Example**: `ExtractionService` only extracts, `PIIService` only redacts
- **Benefit**: Each service can be tested/changed independently

#### 2️⃣ **Pipeline Pattern**
- **Lesson**: Data flows through stages sequentially
- **Example**: Extract → Clean → Normalize → Classify → Redact → Store
- **Benefit**: Each stage transforms data slightly

#### 3️⃣ **Error Handling & Resilience**
- **Lesson**: Systems should not crash on one bad input
- **Example**: If one document fails, pipeline continues with others
- **Benefit**: Partial success is better than total failure

#### 4️⃣ **Duplicate Detection**
- **Lesson**: Hash-based deduplication is fast (O(1))
- **Example**: SHA256 hash prevents reprocessing same content
- **Benefit**: Saves compute, prevents data duplication

#### 5️⃣ **API Design**
- **Lesson**: Simple, RESTful endpoints are easy to use
- **Example**: POST /process to start, GET /status to check
- **Benefit**: Background jobs + polling for progress

#### 6️⃣ **Hybrid Classification (LLM + Rules)**
- **Lesson**: AI isn't perfect alone; combine with rule-based checks
- **Example**: AI says GST, but check for "GSTIN" keyword
- **Benefit**: Higher accuracy than either method alone

#### 7️⃣ **Cloud Storage Integration**
- **Lesson**: S3 is useful for:
  - Scalability (store millions of files)
  - Distribution (access from anywhere)
  - Durability (auto-backup)
- **Example**: Files stored in `raw/`, moved to `processed/`

#### 8️⃣ **Atomic Operations**
- **Lesson**: Use locks to prevent race conditions
- **Example**: FileLock ensures CSV isn't corrupted by concurrent writes
- **Benefit**: Data integrity under concurrent access

#### 9️⃣ **Monitoring & Logging**
- **Lesson**: Track everything for debugging and auditing
- **Example**: Every file's journey logged in JSON format
- **Benefit**: Can trace why a file failed

#### 🔟 **Data Privacy (PII Redaction)**
- **Lesson**: Protect sensitive data before storage
- **Example**: Remove names, IDs before saving
- **Benefit**: Compliance with privacy laws

#### 1️⃣1️⃣ **Type Detection (Polymorphism)**
- **Lesson**: Handle multiple input types with one interface
- **Example**: extract_text() works with 15 different file formats
- **Benefit**: Flexible, extensible code

#### 1️⃣2️⃣ **Background Tasks**
- **Lesson**: Long-running tasks shouldn't block the API
- **Example**: Upload returns immediately, processing happens in background
- **Benefit**: Better user experience

---

## 13. ARCHITECTURE DIAGRAM

```
┌─────────────────────────────────────────────────────────────────────┐
│                         USER BROWSER                                 │
│                     (index.html, upload.html)                       │
└────────────────────────┬────────────────────────────────────────────┘
                         │ HTTP Requests
                         ▼
┌─────────────────────────────────────────────────────────────────────┐
│                        FASTAPI SERVER                                │
│  (Port 5000)                                                         │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  app/main.py                                                 │  │
│  │  ├─ Health Router  (/health)                                │  │
│  │  ├─ Processing Router (/process)                            │  │
│  │  ├─ Status Router (/status)                                 │  │
│  │  └─ Metrics Router (/metrics)                               │  │
│  └──────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
           │                                    │
           │ async jobs                        │ fetches status
           ▼                                    ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    PROCESSING SERVICE                                 │
│                                                                      │
│  Core Orchestrator:                                                 │
│  - Manages state (idle/running/error)                              │
│  - Tracks statistics (processed/review/failed/duplicates)          │
│  - Coordinates all other services                                  │
└──────────────────────────────────────────────────────────────────────┘
        │        │         │        │        │        │
        │        │         │        │        │        │
    ┌───▼─┬────┴─┬─────┬──┴───┬───┴─┐┌────┴────────────┐
    │     │      │     │      │     ││                 │
    ▼     ▼      ▼     ▼      ▼     ▼▼                 ▼
┌────┐┌──┐┌──┐┌──┐┌──┐┌──┐┌─────────────┐┌───────┐
│ S3 ││Ex││TC││TN││CS││VS││ PIIService  ││ Other │
│Srv││tr││Cl││Nm││l  ││al││ (Redaction) ││Services││
│    ││Sv││Sv││Sv││Sv ││Sv│└─────────────┘└───────┘
└────┘└──┘└──┘└──┘└──┘└──┘
  ▲
  │ stores/retrieves
  ▼
┌─────────────────────────────────────────────────────────────────────┐
│              AWS S3 CLOUD STORAGE                                    │
│                                                                     │
│  ├─ raw/unprocessed/      (newly uploaded files)                  │
│  ├─ raw/documents/         (small, single-concept files)          │
│  ├─ raw/books/             (large, multi-concept files)           │
│  ├─ processed/             (successfully processed)               │
│  ├─ review/                (needs human review)                   │
│  ├─ failed/                (processing failed)                    │
│  ├─ duplicate/             (already processed content)            │
│  └─ output/                (CSV results & logs)                   │
└─────────────────────────────────────────────────────────────────────┘
        │
        │ reads text from
        ▼
┌─────────────────────────────────────────────────────────────────────┐
│             EXTERNAL AI SERVICE                                      │
│                                                                     │
│  OpenRouter API                                                    │
│  └─ GPT-4o-mini (Classification)                                  │
└─────────────────────────────────────────────────────────────────────┘


┌─────────────────────────────────────────────────────────────────────┐
│              LOCAL STORAGE (temp, logs, output)                      │
│                                                                     │
│  ├─ temp/                  (working directory)                    │
│  ├─ logs/processing.log    (event log)                            │
│  └─ output/                (local CSV copies)                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 14. COMPLETE EXAMPLE: END-TO-END

### Real scenario: Upload a tax notice PDF

```
TIME: 10:00 AM

USER ACTION:
└─ Visits http://localhost:5000
└─ Clicks "Upload Documents"
└─ Selects "gst-notice-2024.pdf" (200KB file)
└─ Clicks "Upload"

SERVER (10:00:05)
├─ Generates session_id: "sess_abc123"
├─ Receives PDF file
├─ Uploads to S3: raw/unprocessed/sess_abc123/gst-notice-2024.pdf
├─ Starts background job
└─ Returns: {"status": "uploaded", "session_id": "sess_abc123"}

USER:
└─ Sees: "Upload successful! Processing started..."
└─ Checks progress: GET /status

BACKGROUND JOB (still 10:00:05)
├─ ProcessingService.run_full_pipeline("sess_abc123")
├─ Is_processing = true
└─ Current_stage = "Triage"

PHASE 1: TRIAGE (10:00:05 - 10:00:08)
├─ Lists: s3://bucket/raw/unprocessed/sess_abc123/
├─ Finds: gst-notice-2024.pdf
├─ Downloads to: temp/gst-notice-2024.pdf
├─ ExtractionService.extract_text()
│  ├─ Detects: PDF format
│  ├─ Uses: pdfplumber
│  └─ Extracts: "The GST department notifies that..."
│     (200KB of text)
├─ Analyzes: "Chapter 1"? No. "Table of contents"? No. Under 50 pages? Yes.
├─ Decides: DOCUMENT (not a book)
├─ Moves S3: -> raw/documents/sess_abc123/gst-notice-2024.pdf
└─ Deletes: temp file

PHASE 2: DOCUMENT PROCESSING (10:00:08 - 10:00:35)

Step 1: Download
├─ S3 → temp/gst-notice-2024.pdf ✓

Step 2-3: Extract & Clean
├─ Extract: "The GST...department...amount..."
├─ Clean: Removes emojis, symbols
└─ Result: "The GST department notifies..."

Step 4: Normalize
└─ lowercase, collapse spaces
└─ "the gst department notifies..."

Step 5: Classify with AI
├─ Calls: OpenRouter API
├─ Model: GPT-4o-mini
├─ Prompt: "Classify this tax document"
├─ Response:
│  {
│    "domain": "GST",
│    "sub_domain": "NOTICE",
│    "confidence": 94
│  }
└─ Result: GST NOTICE (94% confident)

Step 6: Validate
├─ Check: Is "gstin" or "gstr" in text?
├─ Found: "GSTIN: 27AABFN5055K2Z5"
├─ Verdict: Domain keywords present ✓
├─ Adjusted confidence: 94% (unchanged)

Step 7: Redact PII
├─ Find patterns:
│  ├─ PAN: "ABCDE1234F" → "(pan)"
│  ├─ Name: "Raj Kumar" → "(name)"
│  ├─ Address: "Bangalore" → "(address)"
│  ├─ Phone: "9876543210" → "(phone)"
│  └─ Amount: "$50000" (not sensitive, keep)
├─ Redacted text: "The GST department notifies (name) at (address)..."

Step 8: Hash
├─ SHA256(redacted_text)
├─ Result: a1b2c3d4e5f6g7h8i9j0...

Step 9: Duplicate check
├─ CSV lookup: Does hash exist?
├─ Database: "Checked 5000 existing hashes"
├─ Result: NOT FOUND (unique file) ✓

Step 10-12: CSV Store + JSON Build
├─ Create record:
│  {
│    "filename": "gst-notice-2024.pdf",
│    "domain": "GST",
│    "sub_domain": "NOTICE",
│    "confidence": 94,
│    "file_hash": "a1b2c3d4...",
│    "status": "AUTO_APPROVED",
│    "text_sample": "The GST department..."
│  }
├─ Append to CSV
└─ Upload CSV to S3

Step 13: Route to Final Location
├─ Confidence: 94% ≥ 85%? YES
├─ Status: AUTO_APPROVED
├─ Move file: raw/documents/...
│            → processed/GST/NOTICE/gst-notice-2024.pdf

Logging
└─ logs/processing.log:
   {
     "filename": "gst-notice-2024.pdf",
     "status": "AUTO_APPROVED",
     "domain": "GST",
     "confidence": 94,
     "duration_ms": 27000,
     "timestamp": "2024-03-27T10:00:35Z"
   }

COMPLETE! (10:00:35)
├─ is_processing = false
├─ current_stage = null
├─ stats: {processed: 1, review: 0, duplicates: 0, failed: 0}
├─ File now at: s3://bucket/processed/GST/NOTICE/gst-notice-2024.pdf
└─ Result in: master_documents.csv

USER: Checks status (10:00:40)
└─ GET /api/cleaning/status
└─ Returns:
   {
     "is_processing": false,
     "current_state": "idle",
     "stats": {
       "processed": 1,
       "review": 0,
       "duplicates": 0,
       "failed": 0,
       "total": 1
     },
     "error": null
   }

USER SEES: ✓ Success! 1 document processed.
```

---

## 15. QUICK REFERENCE

### Important Configuration (`.env` file)

```env
# Cloud Storage
AWS_ACCESS_KEY_ID=xxx
AWS_SECRET_ACCESS_KEY=yyy
AWS_REGION=us-east-1
S3_BUCKET_NAME=my-tax-bucket

# AI Classification
OPENROUTER_API_KEY=zzz

# Processing Settings
CONFIDENCE_THRESHOLD=85  # 85%+ = auto-approve
MIN_TEXT_EXTRACTED=50    # minimum characters
MAX_FILE_SIZE=536870912  # 500MB
CHUNK_SIZE=1200          # for summarization
PROCESSING_TIMEOUT=120   # seconds per file

# Port
SERVER_PORT=5000
API_PREFIX=/api/cleaning
```

### Files by Purpose

| Purpose | Files |
|---------|-------|
| **Start server** | `main.py` |
| **API endpoints** | `app/routers/` |
| **Core logic** | `app/services/` |
| **Website UI** | `app/templates/`, `app/static/` |
| **Settings** | `app/config.py` |
| **Results** | `output/master_documents.csv`, `output/master_books.csv` |
| **Logs** | `logs/processing.log` |
| **Tests** | `test_debug.py`, `pytest.ini` |

### Key Numbers to Remember

| Metric | Value |
|--------|-------|
| **Port** | 5000 |
| **Max confidence** | 100% |
| **Auto-approve threshold** | 85% |
| **Max file size** | 500MB |
| **Min extracted text** | 50 characters |
| **Processing timeout** | 120 seconds |
| **Max retries** | 3 attempts |
| **Hash length** | 64 characters (SHA256 hex) |
| **Book chunk size** | 25k-30k characters |
| **Cost per classification** | ~$0.00015 (0.15 cents) |

---

## 🎓 SUMMARY

You now understand:

1. ✅ **What the project does**: Processes tax documents automatically
2. ✅ **Why it exists**: Saves time, ensures privacy, prevents duplicates
3. ✅ **How it works**: 13-step pipeline for documents, 9-step for books
4. ✅ **Architecture**: Microservices + API + Background jobs
5. ✅ **File flow**: Upload → S3 → Triage → Processing → Results → S3
6. ✅ **Key services**: Extraction, Classification, Redaction, CSV storage
7. ✅ **Error handling**: Retry logic, timeouts, graceful failures
8. ✅ **Data privacy**: PII redaction before storage
9. ✅ **Quality checks**: AI + keyword validation
10. ✅ **Monitoring**: JSON logging for all events

**The entire system is designed for reliability, privacy, and accuracy in processing Indian tax documents automatically.**
