"""Quick smoke checks for JSON → Markdown (no CSV / no live S3)."""

from app.services import json_builder
from app.services.markdown_service import json_to_markdown

if __name__ == "__main__":
    sj = json_builder.build_document_structured(
        domain="gst",
        sub_domain="form",
        clean_text="Hello world",
        filename="sample.pdf",
        file_hash="abc123",
        classification_confidence=90,
        validation_adjusted_confidence=88,
        processing_status="AUTO_APPROVED",
        entities_removed=0,
    )
    md = json_to_markdown(sj)
    print(md)
