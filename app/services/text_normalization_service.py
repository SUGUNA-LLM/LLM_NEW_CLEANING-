"""Simple text normalization utility used by ProcessingService.

The normalization logic prepares raw extracted text for subsequent
processing stages. At minimum it should:

* collapse extra whitespace
* trim leading/trailing characters
* provide a version suitable for classification (e.g. lowercased).

This module returns a dict containing both the cleaned text for storage
and a normalized string for the classifier.
"""

import re


def normalize_text(raw_text: str) -> dict:
    """
    Normalize text while preserving meaningful line structure.

    - Collapses runs of blank lines (3+ newlines → 2)
    - Collapses runs of spaces/tabs on a single line to one space
    - Does NOT join lines together (preserves paragraph/table structure)
    - Returns both structure-preserving clean_text and a single-line
      version for the classifier.
    """
    # Normalize line endings
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")

    # Collapse runs of spaces/tabs within each line
    lines = []
    for line in text.split("\n"):
        lines.append(re.sub(r"[ \t]+", " ", line).strip())

    # Rejoin, then collapse 3+ consecutive blank lines to 2
    clean = "\n".join(lines)
    clean = re.sub(r"\n{3,}", "\n\n", clean).strip()

    # Single-line version for classifier only
    classification_ready = " ".join(clean.split()).lower()

    return {
        "clean_text": clean,
        "normalized_for_classification": classification_ready,
    }
