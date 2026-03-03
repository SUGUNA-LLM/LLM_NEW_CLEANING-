class ValidationService:
    """Guardrail validation layer for post-classification checks.

    Implements domain-specific keyword validation to adjust model confidence
    based on domain-relevant signals present (or absent) in the document.
    This ensures model outputs don't override domain knowledge.
    """

    def __init__(self):
        # keyword guardrails per domain
        self.domain_keywords = {
            "GST": ["gstin", "gstr", "cgst", "sgst", "igst", "gst", "arn"],
            "IT": ["pan", "aadhaar", "income tax", "itr", "assessment", "cit"],
            "TDS": ["tds", "tan", "form 16", "form 24q", "form 26q"],
            "ROC": ["cin", "din", "companies act", "mca", "inc"],
        }

    def adjust_confidence(self, domain: str, sub_domain: str, confidence: float, text: str = "") -> float:
        """Apply guardrail validation and return adjusted confidence.

        If domain is assigned by LLM but guardrail keywords are absent,
        reduce confidence by 10 points as a safety margin.

        Parameters
        ----------
        domain : str
            Classification domain (GST, IT, TDS, ROC, OTHER)
        sub_domain : str
            Classification sub-domain
        confidence : float
            Original LLM confidence
        text : str
            Document text to check for guardrail keywords

        Returns
        -------
        float
            Adjusted confidence (original if guardrails pass, reduced if weak)
        """
        if not text or domain == "OTHER" or domain == "other":
            return confidence

        domain_upper = domain.upper()
        if domain_upper not in self.domain_keywords:
            return confidence

        # count keyword occurrences
        text_lower = text.lower()
        keyword_count = sum(
            1 for kw in self.domain_keywords[domain_upper]
            if kw in text_lower
        )

        # if domain assigned but no guardrail keywords found, reduce confidence
        if keyword_count == 0 and confidence >= 50:
            adjusted = confidence - 10
            return max(adjusted, 0)

        return confidence
