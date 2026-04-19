# LLM_NEW_CLEANING: Full System Analysis & Educational Walkthrough

This document provides a deep dive into the "Tax AI Pipeline" project, explained from scratch for someone with zero programming knowledge.

## 1. PROJECT OVERVIEW

### What is this project doing?
This project is an **Automated Tax Document Assistant**. It takes a pile of messy digital files (PDFs, images, Word docs), reads them using AI, figures out what kind of tax documents they are, cleans up the text, and hides private information (like Aadhaar or PAN numbers) to keep things safe.

### What problem does it solve?
Tax professionals often have thousands of documents. Manually reading each one to categorize it and "blacking out" sensitive info is slow and error-prone. This system does it automatically in seconds.

### Real-world Analogy: The Smart Library Assistant
Imagine a library that receives giant boxes of unsorted papers every day. 
1.  **The Receptionist (API)**: Accepts the boxes from customers.
2.  **The Sorter (Triage)**: Quickly looks at a paper. Is it a thin receipt (Document) or a thick 500-page manual (Book)?
3.  **The Reader (Extraction)**: Uses a magnifying glass to read even the blurriest handwriting (OCR).
4.  **The Expert (Classification)**: An expert who knows exactly if a paper is about "GST", "Income Tax", or "TDS".
5.  **The Security Guard (PII Redaction)**: Uses a black marker to cover up names and ID numbers before anyone else sees them.
6.  **The Filing Cabinet (CSV/S3)**: Files everything away neatly so it can be found later.

---

## 2. PROJECT STRUCTURE (TREE EXPLANATION)

Here is how the project is organized. You can think of these as "departments" in our automated factory:

- [main.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/main.py): **The Ignition Switch**. This is the file you run to start the whole system.
- [requirements.txt](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/requirements.txt): **The Shopping List**. A list of all external tools (libraries) the system needs to work.
- [app/](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app): **The Main Factory**.
    - [main.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/main.py): **The Factory Layout**. Defines the available "windows" (API endpoints) where users can interact.
    - [config.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/config.py): **The Settings Panel**. Stores "secrets" like API keys and rules for processing.
    - [routers/](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/routers): **The Task Managers**.
        - [processing.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/routers/processing.py): Manages the "Process This" requests.
        - [health.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/routers/health.py): A simple "Are you awake?" check for the system.
        - [status.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/routers/status.py): Tells you how many files are done.
    - [services/](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services): **The Specialized Workers**.
        - [processing_service.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/processing_service.py): **The Boss**. Orchestrates everyone else.
        - [extraction_service.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/extraction_service.py): **The Reader**. Converts files into raw text.
        - [classification_service.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/classification_service.py): **The Expert**. Uses AI to "know" what the document is.
        - [pii_service.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/pii_service.py): **The Eraser**. Hides sensitive data.
        - [s3_service.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/s3_service.py): **The Courier**. Moves files to/from Amazon's cloud storage (S3).
        - [csv_service.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/csv_service.py): **The Clerk**. Writes the final results into an Excel-like sheet.
    - [templates/](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/templates): **The User Interface**. The web pages you see in your browser.

---

## 3. EXECUTION FLOW

What happens when you run `python main.py`?

1.  **Ignition**: [main.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/main.py) runs. It tells a tool called `uvicorn` to start the "App".
2.  **Factory Setup**: The `FastAPI` app in [app/main.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/main.py) wakes up. It loads all the "specialized workers" (Services).
3.  **Loading Secrets**: [config.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/config.py) reads your passwords/keys so it can talk to OpenAI (the Brain) and AWS (the Cloud Storage).
4.  **Waiting for Orders**: The system opens its "doors" (API endpoints) and waits for you to visit `http://localhost:5000` or send a file.

---

## 4. API FLOW (END-TO-END)

### The "Process" Request
- **URL**: `/api/cleaning/process`
- **Method**: `POST`
- **What it does**: Tells the system to look at all "unprocessed" files and start the pipeline.
- **Full Journey**:
    1.  **User** clicks "Run Pipeline".
    2.  **API Handler** ([processing.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/routers/processing.py)) checks if someone else is already working (using a "Lock").
    3.  **The Boss** ([processing_service.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/processing_service.py)) starts the "Triage" phase.
    4.  **Files** are moved from "unprocessed" to "documents" or "books".
    5.  **Output**: A message saying "Processing job initiated."

---

## 5. FILE UPLOAD FLOW

1.  **Upload**: You go to the "Upload" page in your browser.
2.  **Selection**: You pick files (PDFs, Images) and say if they are "Documents" or "Books".
3.  **Storage**: The system saves them in a "temp" folder on your computer, then immediately uploads them to a "secure vault" in the cloud (AWS S3).
4.  **Cleanup**: It deletes the "temp" file from your computer.
5.  **Trigger**: It tells the "Boss" to start working on these specific files in the background.

---

## 6. FUNCTION-BY-FUNCTION BREAKDOWN

### [pii_service.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/pii_service.py)
- **[redact(text)](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/pii_service.py#105-232)**: 
    - **In**: Raw text. 
    - **Process**: Looks for patterns like "Name:", "[A-Z]{5}[0-9]{4}[A-Z]" (PAN card). 
    - **Out**: Text with [(name)](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/routers/processing.py#90-95) or [(pan)](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/routers/processing.py#90-95) instead of real data.

### [classification_service.py](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/classification_service.py)
- **[classify_document(text)](file:///d:/1-c/1and2/LLM_NEW_CLEANING-/app/services/classification_service.py#116-164)**:
    - **In**: A chunk of text from the file.
    - **Process**: Sends the text to OpenAI's "GPT-4o" and asks: "Is this GST, IT, or TDS?"
    - **Out**: The category and its "Confidence Score" (how sure it is).

---

## 7. INTERNAL LOGIC & DATA FLOW

**The Chain of Command**:
`User Request` → `Processing Router` → `Processing Service (The Boss)` → `Extraction Service (The Reader)` → `PII Service (The Eraser)` → `Classification Service (The Expert)` → `CSV Service (The Clerk)` → `S3 Service (The Storage)`.

Data starts as a **Binary File**, becomes **Raw Text**, then gets cleaned into **Structured Data (JSON)**, and finally ends up as a **Line in a Spreadsheet (CSV)**.

---

## 8. FEATURES & CAPABILITIES

*   **Multi-file support**: Handles PDFs, Word, Images, Excel, etc.
*   **OCR (Optical Character Recognition)**: "Reads" text from pictures/scanned PDFs.
*   **AI Classfication**: Uses the same technology as ChatGPT to understand your documents.
*   **Security Safety**: If the system tries to hide MORE THAN 30% of your text, it stops (safety check) to prevent ruining the document.
*   **Concurrency Lock**: Ensures two people don't try to process the same files at the exact same time.

---

## 9. LIMITATIONS & EDGE CASES

*   **Speed**: AI classification takes time (approx 1-2 seconds per file).
*   **Size**: Files over 500MB are ignored to prevent the system from crashing.
*   **Wait times**: If a job is already running, you get a "Busy" message.
*   **OCR errors**: If a scan is too blurry, even the AI might guess wrong.

---

## 10. SIMPLIFIED FLOW (THE RESTAURANT ANALOGY)

1.  **The Customer (You)**: Drops off a bag of ingredients (Files).
2.  **The Waiter (API)**: Takes the bag to the kitchen.
3.  **The Prep Chef (Extraction)**: Chops the ingredients (Extracts text).
4.  **The Head Chef (AI)**: Decides if this is an Italian, Indian, or Chinese dish (Classification).
5.  **The Health Inspector (PII Service)**: Removes anything dangerous or tiny hairs (Hides private data).
6.  **The Plater (CSV Service)**: Puts the final meal on a plate and records the bill in the logbook.

---

## 11. VISUAL FLOW

```mermaid
graph LR
    A[User Uploads File] --> B[S3 Storage]
    B --> C[Text Extraction]
    C --> D[PII Redaction]
    D --> E[LLM Classification]
    E --> F[CSV Record]
    F --> G[Processed S3 Folder]
```

---

## 12. KEY LEARNING SUMMARY

*   **Services**: Breaking a big job into small, specialized "workers".
*   **Pipelines**: Passing data from one step to the next in a strict order.
*   **Cloud (S3)**: Storing files online so they aren't lost if your computer turns off.
*   **AI Guardrails**: Checking if the AI is being "too aggressive" with its cleaning.
