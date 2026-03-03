import re
import spacy
from typing import Dict, Any, List


class PIIService:
    """Service responsible for detecting and redacting personally
    identifiable information (PII) from text.  Redactions are replaced
    with structured, semantic tokens (e.g. ``(NAME)``, ``(PAN)``) and a
    log of all changes is returned.

    The spaCy model is loaded once during initialization for performance
    reasons.  Regular expressions are applied in a strict order to avoid
    conflicts and double-redaction.
    """

    def __init__(self):
        try:
            self.nlp = spacy.load("en_core_web_sm")
        except Exception:
            # fallback to None; caller should handle missing model gracefully
            self.nlp = None

        # -------- REGEX PATTERNS --------
        # Patterns are ordered explicitly; the ``redact`` method will
        # iterate according to ``self.patterns_order`` to honour the
        # execution order defined in the requirements.
        self.patterns: Dict[str, str] = {
            "PAN": r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
            # block Aadhaar-looking sequences; avoid matching inside phone numbers by
            # rejecting a preceding '+' if present
            "AADHAAR": r"(?<!\+)\b\d{4}\s?\d{4}\s?\d{4}\b",
            "GSTIN": r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]\b",
            "IFSC": r"\b[A-Z]{4}0[A-Z0-9]{6}\b",
            # account numbers 9–18 digits, not adjacent to letters
            "ACCOUNT": r"(?<![A-Za-z])\b\d{9,18}\b(?![A-Za-z])",
            # phone: optionally +91 prefix, ten digits starting 6-9
            # use lookarounds instead of \b so '+' doesn't block matching
            "PHONE": r"(?<!\w)(?:\+91[-\s]?)?[6-9]\d{9}(?!\w)",
            "EMAIL": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
            "PINCODE": r"\b[1-9][0-9]{5}\b",
        }

        # The order in which regex patterns should be applied
        self.patterns_order: List[str] = [
            "PAN",
            "AADHAAR",
            "GSTIN",
            "IFSC",
            "ACCOUNT",
            "PHONE",
            "EMAIL",
            "PINCODE",
        ]

        # Address keywords used to disambiguate GPE/LOC entities
        self.address_keywords = [
            "street", "road", "nagar", "colony", "flat", "block",
            "district", "chennai", "mumbai", "delhi", "bangalore",
            "india",
        ]

        # Common tokens that spaCy may falsely label as PERSON; skip these
        self.ignore_person_terms = {
            "email",
            "phone",
            "address",
            "pincode",
            "gstin",
            "ifsc",
            "pan",
            "aadhaar",
            "account",
        }

    # =====================================================
    # MAIN REDACTION FUNCTION
    # =====================================================
    def redact(self, text: str) -> Dict[str, Any]:
        """Deterministic span-based PII redaction engine.

        Collects all candidate spans, resolves overlaps, and applies redactions
        in reverse order (end to start) to avoid position shifting issues.
        """

        spans: List[Dict[str, Any]] = []

        def add_span(start: int, end: int, label: str, original: str):
            # ignore spans that already contain a token
            if re.search(r"\([A-Z]+\)", original):
                return
            spans.append({"start": start, "end": end, "type": label, "original": original})

        def resolve_overlaps(spans_list: List[Dict[str, Any]]):
            """Remove overlapping spans, keeping the longest one."""
            if not spans_list:
                return []
            spans_sorted = sorted(spans_list, key=lambda s: (s["start"], -s["end"]))
            result = [spans_sorted[0]]
            for span in spans_sorted[1:]:
                last = result[-1]
                if span["start"] < last["end"]:
                    # overlapping; keep the longer span
                    if span["end"] - span["start"] > last["end"] - last["start"]:
                        result[-1] = span
                else:
                    result.append(span)
            return result

        # ===== REGEX DETECTIONS =====
        regex_rules = [
            ("PAN", self.patterns["PAN"]),
            ("AADHAAR", self.patterns["AADHAAR"]),
            ("PHONE", self.patterns["PHONE"]),
            ("EMAIL", self.patterns["EMAIL"]),
            ("IFSC", self.patterns["IFSC"]),
            ("GSTIN", self.patterns["GSTIN"]),
            ("ACCOUNT", self.patterns["ACCOUNT"]),
            ("PINCODE", self.patterns["PINCODE"]),
        ]
        for label, patt in regex_rules:
            for m in re.finditer(patt, text):
                add_span(m.start(), m.end(), label, m.group())

        # Remove ACCOUNT spans that overlap with AADHAAR
        aadhaars = [(s["start"], s["end"]) for s in spans if s["type"] == "AADHAAR"]
        spans = [
            s for s in spans
            if not (s["type"] == "ACCOUNT" and any(
                a0 <= s["start"] < a1 or a0 < s["end"] <= a1
                for a0, a1 in aadhaars
            ))
        ]

        # ===== LINE-BASED NAME DETECTION =====
        # Match lines like "Name: John Doe" but NOT "PAN: ..." or other keys
        for m in re.finditer(r"(?im)^name\s*:\s*([^\n]+)$", text):
            val = m.group(1).strip()
            # Skip if the value looks like a code (all caps, contains digits)
            if len(val) > 3 and not re.match(r"^[A-Z0-9]+$", val):
                add_span(m.start(1), m.end(1), "NAME", val)

        # ===== ADDRESS BLOCK DETECTION =====
        # Match "Address:" followed by content on the same line(s)
        # Stop at the next line that starts with a known key
        pattern = r"(?i)address\s*[:\-]\s*([^\n]+)"
        for m in re.finditer(pattern, text):
            addr_text = m.group(0).strip()
            if len(addr_text) > 10:  # avoid very short matches
                add_span(m.start(), m.end(), "ADDRESS_BLOCK", addr_text)

        # ===== SPACY NER DETECTION =====
        if self.nlp:
            doc = self.nlp(text)
            # Get all existing spans for overlap checking
            existing_spans = [(s["start"], s["end"]) for s in spans]
            
            for ent in doc.ents:
                # Skip if overlaps with an existing span
                overlaps = any(
                    e_start < ent.end_char and ent.start_char < e_end
                    for e_start, e_end in existing_spans
                )
                if overlaps:
                    continue
                    
                if ent.label_ == "PERSON":
                    original = ent.text.strip()
                    lower = original.lower()
                    # Skip common non-names
                    if lower in self.ignore_person_terms or len(original) < 3:
                        continue
                    # Skip if it looks like a code (all caps with digits)
                    if re.match(r"^[A-Z0-9]+$", original):
                        continue
                    add_span(ent.start_char, ent.end_char, "NAME", original)
                elif ent.label_ in ("GPE", "LOC") and len(ent.text) > 4:
                    # Check if address keywords appear nearby (within 80 chars)
                    ctx = text[max(0, ent.start_char - 80) : ent.end_char + 80].lower()
                    if any(k in ctx for k in self.address_keywords):
                        add_span(ent.start_char, ent.end_char, "ADDRESS", ent.text)

        # ===== RESOLVE OVERLAPS AND SORT =====
        final_spans = resolve_overlaps(spans)
        final_spans.sort(key=lambda s: s["start"])

        # ===== RECONSTRUCT TEXT (reverse order to avoid position shifts) =====
        redaction_log: List[Dict[str, Any]] = []
        final_spans.sort(key=lambda s: s["start"], reverse=True)  # reverse order
        
        result_text = text
        for sp in final_spans:
            token = f"({sp['type']})"
            result_text = result_text[:sp["start"]] + token + result_text[sp["end"]:]
            redaction_log.append(
                {
                    "type": sp["type"],
                    "original": sp["original"],
                    "replacement": token,
                    "start": sp["start"],
                    "end": sp["end"],
                }
            )

        # Reverse log to maintain chronological order
        redaction_log.reverse()

        return {
            "clean_text": result_text,
            "entities_removed": len(redaction_log),
            "redaction_log": redaction_log,
        }

