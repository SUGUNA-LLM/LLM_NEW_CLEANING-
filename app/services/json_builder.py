from datetime import datetime


def build_document_structured(
    domain,
    sub_domain,
    clean_text,
    filename,
    file_hash,
    classification_confidence,
    validation_adjusted_confidence,
    processing_status,
    entities_removed,
):
    """Build the complete internal structured JSON for a processed document.

    This object contains all metadata and is the single source of truth
    for the document's processing state. The CSV record is derived from this.

    Parameters
    ----------
    domain: str
        Classified domain (GST, IT, TDS, ROC, OTHER)
    sub_domain: str
        Classified sub-domain
    clean_text: str
        Document text post-redaction
    filename: str
        Original filename
    file_hash: str
        SHA256 of clean_text
    classification_confidence: int
        LLM confidence (0–100)
    validation_adjusted_confidence: int
        Confidence after guardrail validation
    processing_status: str
        AUTO_APPROVED or REVIEW
    entities_removed: int
        Count of PII entities redacted

    Returns
    -------
    dict
        Complete structured JSON object
    """
    return {
        "domain": domain,
        "sub_domain": sub_domain,
        "clean_text": clean_text,
        "original_filename": filename,
        "file_hash": file_hash,
        "classification_confidence": classification_confidence,
        "validation_adjusted_confidence": validation_adjusted_confidence,
        "processing_status": processing_status,
        "entities_removed": entities_removed,
        "model_version": "gpt-4o-mini",
        "processed_timestamp": datetime.utcnow().isoformat() + "Z",
    }


def build_document_csv_record(structured_json):
    """Extract minimal CSV-safe fields from structured JSON.

    Only stores essential fields to master CSV; full metadata available
    in structured JSON for future analytics.
    """
    return {
        "domain": structured_json["domain"],
        "sub_domain": structured_json["sub_domain"],
        "clean_text": structured_json["clean_text"],
        "original_filename": structured_json["original_filename"],
        "file_hash": structured_json["file_hash"],
        "classification_confidence": structured_json["classification_confidence"],
        "processing_status": structured_json["processing_status"],
        "processed_timestamp": structured_json["processed_timestamp"],
    }


def build_book_chunk_record(text_chunk, filename, file_hash, chunk_number, total_chunks):
    """Build structured JSON for a book chunk (no classification or PII).

    Book processing skips ML-intensive steps; just index and store.
    """
    return {
        "type": "BOOK",
        "domain": "BOOK",
        "sub_domain": "GENERAL",
        "text": text_chunk,
        "original_filename": filename,
        "file_hash": file_hash,
        "chunk_number": chunk_number,
        "total_chunks": total_chunks,
        "processed_timestamp": datetime.utcnow().isoformat() + "Z",
    }
