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
    """Normalize the incoming text.

    Parameters
    ----------
    raw_text : str
        The text produced by the extractor service.

    Returns
    -------
    dict
        Keys:
        - ``clean_text``: whitespace-collapsed version ready for storage/redaction
        - ``normalized_for_classification``: lowercased (and optionally
          shortened) version expected by the classification model.
    """

    # collapse whitespace (including newlines) to single spaces
    clean = " ".join(raw_text.split())
    # grammatical normalization could go here; for now just lowercase
    classification_ready = clean.lower()

    return {
        "clean_text": clean,
        "normalized_for_classification": classification_ready,
    }
