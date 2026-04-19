import os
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

    Includes ``doc_name`` and ``sections`` for Markdown / ingestion consumers.
    """
    doc_name = os.path.splitext(filename)[0] or "Document"
    return {
        "doc_id": file_hash,
        "doc_name": doc_name,
        "sections": [
            {
                "title": f"{str(domain).upper()} / {str(sub_domain).upper()}",
                "content": clean_text,
            }
        ],
        "legal_structure": None,
        "footnotes": [],
        "source": {"type": "DOCUMENT"},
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


def build_legal_document_structured(
    *,
    filename: str,
    file_hash: str,
    clean_text: str,
    legal_structure: dict,
    footnotes: list[str],
    extraction: dict,
):
    """Structured JSON for legal documents/books suitable for RAG + retrieval."""
    doc_name = os.path.splitext(filename)[0] or "Document"
    return {
        "doc_id": file_hash,
        "doc_name": doc_name,
        "type": "LEGAL_BOOK",
        "domain": "legal",
        "sub_domain": "book",
        "sections": [],
        "clean_text": clean_text,
        "legal_structure": legal_structure,
        "footnotes": footnotes or [],
        "source": {
            "type": "LEGAL_BOOK",
            "original_filename": filename,
            "extraction": {
                "page_count": extraction.get("page_count"),
                "block_count": len(extraction.get("blocks") or []),
            },
        },
        "original_filename": filename,
        "file_hash": file_hash,
        "processed_timestamp": datetime.utcnow().isoformat() + "Z",
    }


def build_book_aggregated_structured(
    filename: str,
    file_hash: str,
    chunks: list,
    domain: str,
    sub_domain: str,
):
    """Single JSON artifact for a book with one section per chunk (ingestion-friendly)."""
    doc_name = os.path.splitext(filename)[0] or "Document"
    sections = []
    for idx, chunk in enumerate(chunks, start=1):
        sections.append(
            {
                "title": f"Section {idx} / {len(chunks)}",
                "content": chunk,
            }
        )
    return {
        "doc_id": file_hash,
        "doc_name": doc_name,
        "type": "BOOK",
        "domain": domain,
        "sub_domain": sub_domain,
        "sections": sections,
        "chunk_count": len(chunks),
        "original_filename": filename,
        "file_hash": file_hash,
        "processed_timestamp": datetime.utcnow().isoformat() + "Z",
    }


def build_book_chunk_record(text_chunk, filename, file_hash, chunk_number, total_chunks):
    """Build structured JSON for a book chunk (legacy row shape; optional tooling)."""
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
