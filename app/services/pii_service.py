import re
import spacy
from typing import Dict, Any, List
from app.config import settings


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
            self.nlp = spacy.load("en_core_web_trf")
            self._nlp_model = "en_core_web_trf"
        except OSError:
            try:
                self.nlp = spacy.load("en_core_web_sm")
                self._nlp_model = "en_core_web_sm"
                import warnings

                warnings.warn(
                    "[PII] en_core_web_trf not found. Falling back to en_core_web_sm. "
                    "PII detection accuracy will be reduced. Run: python -m spacy download en_core_web_trf",
                    RuntimeWarning,
                    stacklevel=2,
                )
            except OSError:
                self.nlp = None
                self._nlp_model = "none"
                import warnings

                warnings.warn(
                    "[PII] No spaCy model found. NER-based PII detection is DISABLED. "
                    "Only regex patterns will run. Install spaCy and download a model.",
                    RuntimeWarning,
                    stacklevel=2,
                )

        # -------- FIELD-BASED PATTERNS (NEW) --------
        self.field_patterns = {
            # Keep name extraction tight (avoid swallowing entire paragraphs)
            "name": r"(?i)\bname\s*[:\-]\s*([A-Za-z][A-Za-z .'\-]{1,80})\b",
            "address": r"(?i)(?:Address)\s*[:\-]\s*(.+?)(?:\n[A-Z][a-zA-Z ]+:|\n\n|\Z)",
            "pan": r"(?i)(?:PAN)\s*[:\-]?\s*([A-Z]{5}[0-9]{4}[A-Z])",
            "aadhaar": r"(?i)(?:Aadhaar)\s*[:\-]?\s*(\d{4}\s?\d{4}\s?\d{4})",
            "gstin": r"(?i)(?:GSTIN)\s*[:\-]?\s*([0-9A-Z]{15})",
            "phone": r"(?i)(?:Phone|Mobile)\s*[:\-]?\s*([6-9]\d{9})",
            "email": r"(?i)(?:Email)\s*[:\-]?\s*([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)",
        }

        # -------- REGEX PATTERNS (LAYER 1 - HIGH PRECISION) --------
        self.patterns: Dict[str, str] = {
            "PAN": r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
            "AADHAAR": r"\b\d{4}\s?\d{4}\s?\d{4}\b",
            "PHONE": r"\b[6-9]\d{9}\b",
            "EMAIL": r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+",
            "GSTIN": r"\d{2}[A-Z]{5}\d{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]",
            "ACCOUNT_NO": r"\b\d{9,18}\b",
            "IFSC": r"[A-Z]{4}0[A-Z0-9]{6}",
            "CREDIT_CARD": r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b",
            # Honorific + Name (common in Indian tax/legal PDFs)
            "NAME_HONORIFIC": r"\b(?:Mr|Mrs|Ms|Miss|Dr|Shri|Smt)\.?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3}\b",
        }

        # Mapping of internal types to user-facing placeholders
        self.placeholders = {
            "name": "(name)",
            "address": "(address)",
            "phone": "(phone)",
            "email": "(email)",
            "pan": "(pan)",
            "aadhaar": "(aadhaar)",
            "gstin": "(gstin)",
            "account_number": "(account_number)",
            "ifsc": "(ifsc)",
            "credit_card": "(credit_card)",
            # Mapping legacy/NER labels for compatibility
            "NAME": "(name)",
            "ADDRESS": "(address)",
            "PHONE": "(phone)",
            "EMAIL": "(email)",
            "PAN": "(pan)",
            "AADHAAR": "(aadhaar)",
            "GSTIN": "(gstin)",
            "ACCOUNT_NO": "(account_number)",
            "IFSC": "(ifsc)",
            "CREDIT_CARD": "(credit_card)",
            "PERSON": "(name)",
            "ORG": "(organization)",
            "GPE": "(address)",
            "LOC": "(address)",
        }

        # Address keywords used for context-aware address detection
        self.address_keywords = [
            "street", "road", "salai", "nagar", "colony", "square", "chennai",
            "mumbai", "delhi", "bangalore", "hyderabad", "pune", "kolkata",
            "floor", "building", "apartment", "flat", "block", "sector", "lane"
        ]

        # Legal keywords to skip for ORG detection
        self.legal_keywords = {
            "high court", "supreme court", "district court", "tribunal",
            "income tax department", "gst department", "ministry", "government"
        }

        # Min confidence required for redaction
        self.min_confidence = 0.75
        self.regex_confidence = 0.95
        self.ner_confidence = 0.75

        # Redaction threshold (30% of words)
        self.redaction_threshold = getattr(settings, "PII_REDACTION_THRESHOLD", 0.3)

    # =====================================================
    # MAIN REDACTION FUNCTION
    # =====================================================
    def redact(self, text: str) -> Dict[str, Any]:
        """Multi-layer PII detection and global redaction engine with entity memory."""
        if not text:
            return {"clean_text": text, "entities_removed": 0, "redaction_log": []}

        # Memory of detected entities (sets to ensure uniqueness)
        detected_entities: Dict[str, set] = {
            "name": set(),
            "address": set(),
            "pan": set(),
            "aadhaar": set(),
            "gstin": set(),
            "phone": set(),
            "email": set(),
            "account_number": set(),
            "ifsc": set(),
            "credit_card": set(),
            "organization": set(),
        }

        # ----- 1. Field-Based Extraction (Primary Logic) -----
        # Detect structured fields like "Name: Ramesh"
        for field, pattern in self.field_patterns.items():
            flags = re.IGNORECASE
            if field == "address":
                flags |= re.DOTALL
            
            for m in re.finditer(pattern, text, flags=flags):
                val = m.group(1).strip()
                if len(val) > 2:
                    detected_entities[field].add(val)

        # ----- 2. Fallback Detection (Regex + NER) -----
        # Layer 1: Regex
        for label, pattern in self.patterns.items():
            for m in re.finditer(pattern, text):
                val = m.group().strip()
                mapped_label = label.lower().replace("account_no", "account_number")
                # Route special regex labels
                if label == "NAME_HONORIFIC":
                    detected_entities["name"].add(val)
                elif mapped_label in detected_entities:
                    detected_entities[mapped_label].add(val)

        # Layer 2: NER
        if self.nlp:
            doc = self.nlp(text)
            for ent in doc.ents:
                val = ent.text.strip()
                if ent.label_ == "PERSON":
                    if len(val) >= 3:
                        detected_entities["name"].add(val)
                elif ent.label_ == "ORG":
                    if val.lower() not in self.legal_keywords:
                        detected_entities["organization"].add(val)
                elif ent.label_ in ("GPE", "LOC"):
                    if len(val) >= 3:
                        detected_entities["address"].add(val)

        # Merge ADDRESS logic (from previous iteration)
        # If multiple tokens formed an address block, they'd be captured by field patterns or NER.
        # Global redaction will handle them if added to the memory.

        # ----- 3. Global Redaction (consistency across document) -----
        result_text = text
        redacted_log = []

        def _fuzzy_entity_pattern(s: str) -> str:
            """Build a regex that matches the entity with flexible separators.

            This makes replacements work even when PDFs contain extra spacing/punctuation
            like 'R A M E S H', 'Ramesh  Kumar', 'Ramesh-Kumar', 'Ramesh.Kumar'.
            """
            # Split on whitespace first
            parts = [p for p in re.split(r"\s+", s.strip()) if p]
            if not parts:
                return re.escape(s.strip())
            escaped_parts = [re.escape(p) for p in parts]
            # allow spaces and common punctuation between tokens
            sep = r"(?:\s+|[.\-_/]+)"
            return r"\b" + sep.join(escaped_parts) + r"\b"
        
        # Collect all items to redact with their placeholders
        redaction_items = []
        for field, values in detected_entities.items():
            placeholder = self.placeholders.get(field, f"({field})")
            for val in values:
                if val:
                    redaction_items.append({
                        "original": val,
                        "placeholder": placeholder,
                        "type": field.upper()
                    })

        # Sort by length DESC to avoid partial matches (e.g., "Ram" in "Ramesh")
        redaction_items.sort(key=lambda x: len(x["original"]), reverse=True)

        # Track what we've actually replaced
        replaced_count = 0
        
        for item in redaction_items:
            # Use fuzzy matching so names/addresses extracted from PDFs can be found again
            pattern = _fuzzy_entity_pattern(item["original"])
            
            try:
                new_text, count = re.subn(pattern, item["placeholder"], result_text, flags=re.IGNORECASE)
                if count > 0:
                    result_text = new_text
                    replaced_count += count
                    redacted_log.append({
                        "type": item["type"],
                        "original": item["original"],
                        "replacement": item["placeholder"],
                        "count": count
                    })
            except Exception as e:
                # Fallback to no boundaries if word boundaries cause issues (e.g. non-word chars)
                try:
                    pattern_fallback = re.escape(item["original"])
                    new_text, count = re.subn(pattern_fallback, item["placeholder"], result_text, flags=re.IGNORECASE)
                    if count > 0:
                        result_text = new_text
                        replaced_count += count
                except Exception:
                    print(f"[PII] Redaction failed for {item['original']}: {e}")

        # ----- 4. Safety Check -----
        original_word_count = len(re.findall(r"\w+", text))
        if original_word_count > 0 and (replaced_count / original_word_count) > self.redaction_threshold:
            print(f"[PII] Safety check triggered: {replaced_count} entities in {original_word_count} words (>30%). Reverting.")
            return {
                "clean_text": text,
                "entities_removed": 0,
                "redaction_log": [],
                "safety_check_triggered": True
            }

        print(f"[PII] Global Redaction: {replaced_count} matches replaced.")
        
        return {
            "clean_text": result_text,
            "entities_removed": replaced_count,
            "redaction_log": redacted_log,
        }

