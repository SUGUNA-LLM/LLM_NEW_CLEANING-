# Tax AI Pipeline - Production Documentation

Welcome to the **Tax AI Pipeline**. This document provides a complete technical guide for setting up, running, and understanding the system. It is written in simple English to be accessible to everyone, from students to production engineers.

---

## 1. Project Overview

### What this project does
The Tax AI Pipeline is an intelligent system that automatically reads, organizes, and cleans tax documents. It can take a large messy pile of files (PDFs, images, or Word documents) and turn them into neat, structured data.

### Why it exists
Manual data entry for tax forms is slow and prone to mistakes. This project uses Artificial Intelligence (AI) to do the heavy lifting:
- Identifying what kind of document it is (e.g., GST form, ID Card, or Receipt).
- Removing sensitive personal information (PII) like phone numbers and Aadhaar IDs.
- Detecting duplicate files so you don't process the same thing twice.

### Who should use it
- **Tax Professionals**: To automate record-keeping.
- **Legal Teams**: To process large volumes of legal books.
- **Developers**: As a foundation for building intelligent document processing apps.

---


## Quick Start (2 Minutes)

### Step 1: Install Dependencies
```bash
py -3.11 -m venv venv
venv\Scripts\activate
pip install python-multipart
pip install -r requirements.txt 
pip install -r requirements-test.txt
python -m spacy download en_core_web_sm
```
or

py -3.11 -m venv venv

venv\Scripts\activate

pip install fastapi uvicorn boto3 openai pdfplumber PyPDF2 pytesseract spacy python-dotenv pandas python-docx

python -m spacy download en_core_web_sm

### Step 2: Start Server
```bash
python main.py
```

### Step 3: Open in Browser
```
http://localhost:5000
```

---

## Essential Files to Know

### 📋 Documentation (Start Here!)

| File | Purpose | Read Time |
|------|---------|-----------|
| **QUICKSTART_PRODUCTION.md** | How to run the app | 5 min |
| **PRODUCTION_UPGRADE_COMPLETE.md** | Architecture overview | 10 min |
| **CODE_CHANGES_DETAILED.md** | What was changed | 8 min |
| **FINAL_VERIFICATION_REPORT.md** | Verification results | 3 min |

### 💻 Core Application

| File | Purpose |
|------|---------|
| `app/main.py` | FastAPI application entry point |
| `app/services/pii_service.py` | UPGRADED - PII redaction engine |
| `app/services/processing_service.py` | ENHANCED - Pipeline orchestration |
| `app/routers/processing.py` | ENHANCED - Web routes and UI |

### 🎨 User Interface

| File | Purpose |
|------|---------|
| `app/templates/index.html` | Dashboard |
| `app/templates/upload.html` | File upload form |
| `app/templates/progress.html` | Progress monitor |
| `app/static/styles.css` | Styling |
| `app/static/script.js` | Client-side logic |

## 2. System Architecture (Simple Explanation)

The system follows a linear flow. Imagine a factory assembly line:

1.  **File Upload**: You send files through the web dashboard.
2.  **S3 Storage**: Files are safely stored in an AWS S3 bucket (internet storage).
3.  **Segregation**: The system looks at the file size and content.
    -   Small files go to the **Documents** line.
    -   Large files (over 120 pages) go to the **Books** line.
4.  **Processing**: AI reads the text, cleans up "junk" symbols, and classifies the document.
5.  **PII Redaction**: Sensitive data is hidden (e.g., matching a PAN number and replacing it with `(PAN)`).
6.  **CSV Persistence**: The final data is saved into a Master CSV file.
7.  **Routing**: The original file is moved to a specific folder in S3 (e.g., `processed/gst/` or `review/`).

---

## 3. Folder Structure Explanation

Here is what is inside the project folders:

-   **app/**: The heart of the project. Contains all the logic.
-   **app/routers/**: Handles the API "gateways" (how the web communicates with the code).
-   **app/services/**: Specialized tools. One handles S3, another handles AI classification, another handles PII removal.
-   **app/static/**: Visual files like CSS (styling) and JavaScript (interactivity).
-   **app/templates/**: The HTML "blueprints" for the website pages.
-   **logs/**: Text files that record everything the system did (useful for fixing errors).
-   **output/**: This is where the final CSV results are saved locally.
-   **temp/**: A temporary "waiting room" for files while they are being moved.

---

## 4. API Endpoints Documentation

The system communicates using "Endpoints" (specific web addresses).

### GET /api/cleaning/health
-   **Purpose**: Checks if the system is running.
-   **Example Request**: `GET http://localhost:5000/api/cleaning/health`
-   **Example Response**: `{"status": "healthy"}`

### POST /api/cleaning/process
-   **Purpose**: Tells the system to look at the "unprocessed" folder and start working on everything.
-   **Request Body**: None.
-   **Example Request**: `POST http://localhost:5000/api/cleaning/process`
-   **What happens**: Runs the 11-stage pipeline in the background.

### POST /api/cleaning/process-documents
-   **Purpose**: Only processes files in the `raw/documents/` folder.
-   **Example Request**: `POST http://localhost:5000/api/cleaning/process-documents`

### POST /api/cleaning/process-books
-   **Purpose**: Only processes files in the `raw/books/` folder.
-   **Example Request**: `POST http://localhost:5000/api/cleaning/process-books`

### POST /api/cleaning/upload
-   **Purpose**: Accepts files from the UI and puts them in S3.
-   **Request**: Multipart form data with "files" and "doc_type".
-   **Internal**: Saves files locally, uploads to S3, then deletes local copies.

### GET /api/cleaning/status
-   **Purpose**: Returns a progress report.
-   **Example Response**: `{"is_processing": true, "current_stage": "Extracting filename.pdf", "stats": {...}}`

---

## 5. Processing Flow (Detailed Stages)

1.  **Stage 1: Upload**: Files are received via API and saved to AWS S3 storage.
2.  **Stage 2: Segregation**: Files are automatically sorted (Small = Documents, Large = Books).
3.  **Stage 3: Extraction**: Text is pulled out using specialized tools (PDFPlumber or OCR).
4.  **Stage 4: Cleaning**: Junk symbols, emojis, and messy text symbols are removed.
5.  **Stage 5: Classification**: AI reads the text and decides the category (GST, Income Tax, ROC, etc.).
6.  **Stage 6: Validation**: Check if the AI's confidence score is higher than the threshold (default 85).
7.  **Stage 7: PII Redaction**: Sensitive data like names and IDs are replaced with safe labels like `(NAME)`.
8.  **Stage 8: Hashing**: A unique fingerprint is created for the file to prevent processing the same data twice.
9.  **Stage 9: CSV Append**: The result is added as a new row in the Master CSV spreadsheet.
10. **Stage 10: File Routing**: The file is moved to its final folder in S3 based on its category.
11. **Stage 11: Logging**: Every action is saved in a log file so we can see what happened.

---

## 6. CSV Structure Explanation

The results are saved in two main files.

### master_documents.csv
This file stores data from tax forms and receipts. Columns include:
-   **domain**: The tax category (GST, IT, ROC).
-   **sub_domain**: Specific type (Invoice, Receipt, Identity).
-   **clean_text**: The readable text with all sensitive info removed.
-   **original_filename**: Name of the file you uploaded.
-   **file_hash**: Unique fingerprint to block duplicates.
-   **processing_status**: Tells you if it was `AUTO_APPROVED` or needs `REVIEW`.

### master_books.csv
Since books are huge, they are saved in "Chunks" (pieces):
-   **chunk_number**: Which piece this is (e.g., Piece 1 of 50).
-   **total_chunks**: How many total pieces exist for the book.

### Atomic Sync Logic
The CSV is "Atomic." This means before adding a new row, the system downloads the latest version from S3, adds the line, and uploads it back. This ensures no data is ever lost.

---

## 7. Text Cleaning & Encoding Handling

### Why encoding corruption happens
Sometimes text extraction produces messy symbols like `Ã¢` or weird lines of `*******`. This happens when files have old or weird encoding.

### How it is fixed
1.  **Emoji Removal**: Emojis are stripped because they don't belong in tax data.
2.  **UTF-8 Standard**: Everything is converted to a clean UTF-8 format.
3.  **Symbol Stripping**: Repeated symbols (like multiple `####`) are removed.
4.  **Whitespace Fix**: Extra spaces and tabs are removed to make the text neat.

---

## 8. UI Explanation

The web interface helps you manage everything without writing code:

-   **Dashboard**: Shows your options for Documents, Books, or Smart processing.
-   **Multiple File Upload**: Select many files at once from your computer.
-   **Drag & Drop**: Simply drag files onto the icon to start.
-   **Progress Tracking**: A live bar moves across the screen as each file is processed.
-   **Live Status Polling**: The page updates itself every 3 seconds with the latest server info.
-   **Completion Screen**: Shows a green checkmark when every file is finished.
-   **Upload Again Flow**: A simple button to go back and start a new batch.

---

## 9. How to Run the Project

Follow these steps exactly to get started:

1.  **Install Requirements**:
    Run this in your terminal:
    ```bash
    pip install -r requiesment.txt
    ```
2.  **Download AI Tool (spaCy)**:
    ```bash
    python -m spacy download en_core_web_sm
    ```
3.  **Set Environment Variables**:
    Create a file called `.env` in the main folder (see Section 10).
4.  **Run the App**:
    ```bash
    python main.py
    ```
5.  **Access the Dashboard**:
    Open your browser and type: `http://localhost:5000`

---

## 10. Environment Variables Required

You must provide these in your `.env` file:

-   **AWS_ACCESS_KEY_ID**: Your secret Amazon access key.
-   **AWS_SECRET_ACCESS_KEY**: Your secret Amazon password.
-   **S3_BUCKET_NAME**: The name of your storage bucket.
-   **OPENROUTER_API_KEY**: Your key to use the AI brain (GPT-4o-mini).
-   **CONFIDENCE_THRESHOLD**: Set to `85`. Anything lower will go to the "Review" folder.

---

## 11. Error Handling & Logging

-   **What happens if a file fails?**: If the AI cannot read it, the file is moved to the `raw/failed/` folder.
-   **What happens if it is a duplicate?**: It is moved to `raw/documents/duplicate/` and skipped.
-   **Where are logs stored?**: In the `logs/` folder. Look for `pipeline.log`.
-   **How to debug?**: If the UI stops moving, check the terminal where you ran `main.py` for error messages.

---

## 12. Security & Compliance

-   **PII Redaction**: The system hides Names, PAN numbers, Aadhaar, Emails, and Phone numbers.
-   **Hashing**: We use Hashing (SHA256) to verify duplicates. This is a secure "one-way" fingerprint.
-   **Access Control**: All files stay in your own private AWS S3 bucket.

---

## 13. Production Notes

-   **API Prefix**: All addresses start with `/api/cleaning/` to keep things organized.
-   **Port 5000**: This is the default port for this application.
-   **Background Processing**: The server does the work in the background so the website stays fast.
-   **Atomic CSV**: We use a special "Download-Edit-Upload" loop to make sure your data file never gets corrupted.
-   **Structured JSON**: Before saving to CSV, we build a perfect JSON model of the data.

---

## 14. Frequently Asked Questions (FAQ)

**Q: Why did my file go to review?**
A: The AI was less than 85% sure about the category. You should check it manually.

**Q: Why did it move to duplicates?**
A: You already uploaded this exact file before. The system remembered the fingerprint.

**Q: Why is text cleaned?**
A: To remove "junk" characters that confuse AI and make reports look messy.

**Q: Why does processing take time?**
A: Each file is being read page-by-page by a powerful AI brain. Quality takes time!
