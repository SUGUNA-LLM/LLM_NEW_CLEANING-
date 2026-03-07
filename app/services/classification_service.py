import requests
import json
import re
import time
from app.config import settings


class ClassificationService:
    """
    Classifies Indian tax documents into domain + sub_domain using a
    hybrid rule-based + LLM approach.

    DOMAINS:  GST | IT | TDS | ROC | OTHER

    SUB-DOMAINS (14 canonical categories):
        NOTICE          - Any notice issued by authority
        REPLY           - Reply / response / submission to a notice
        FORM            - Returns and forms (GSTR, ITR, 26Q, etc.)
        ACKNOWLEDGEMENT - Receipts and acknowledgements
        ORDER           - Orders (assessment, penalty, court)
        APPEAL          - Appeal documents (CIT(A), ITAT)
        CERTIFICATE     - Certificates (TDS, registration)
        INTIMATION      - Intimations (143(1), GST auto-intimations)
        DEMAND          - Demand notices / liability statements
        REFUND          - Refund orders / refund documents
        REGISTRATION    - Registration documents (GST REG, CIN, DIN)
        COMPLIANCE      - Compliance proofs / filing confirmations
        ASSESSMENT      - Assessment documents / scrutiny reports
        CHALLAN         - Payment challans
        OTHER           - Does not fit above
    """

    # ------------------------------------------------------------------
    # CANONICAL SUB-DOMAINS  (single source of truth)
    # ------------------------------------------------------------------
    CANONICAL_SUBDOMAINS = [
        "NOTICE",
        "REPLY",
        "FORM",
        "ACKNOWLEDGEMENT",
        "ORDER",
        "APPEAL",
        "CERTIFICATE",
        "INTIMATION",
        "DEMAND",
        "REFUND",
        "REGISTRATION",
        "COMPLIANCE",
        "ASSESSMENT",
        "CHALLAN",
        "OTHER",
    ]

    # ------------------------------------------------------------------
    # ALIAS MAP  — every variant LLM might return → canonical
    # ------------------------------------------------------------------
    SUBDOMAIN_ALIASES = {
        # NOTICE
        "NOTICE": "NOTICE",
        "SHOW_CAUSE_NOTICE": "NOTICE",
        "SHOW CAUSE NOTICE": "NOTICE",
        "SCN": "NOTICE",
        "SCRUTINY_NOTICE": "NOTICE",
        "SCRUTINY NOTICE": "NOTICE",
        "LEGAL_NOTICE": "NOTICE",
        "LEGAL NOTICE": "NOTICE",
        "PENALTY_NOTICE": "NOTICE",
        "FINAL_NOTICE": "NOTICE",
        # REPLY
        "REPLY": "REPLY",
        "RESPONSE": "REPLY",
        "SUBMISSION": "REPLY",
        "OBJECTION": "REPLY",
        # FORM
        "FORM": "FORM",
        "GSTR": "FORM",
        "GSTR_1": "FORM",
        "GSTR_3B": "FORM",
        "RETURN": "FORM",
        "GSTR": "FORM",
        "ITR": "FORM",
        "26Q": "FORM",
        "24Q": "FORM",
        "FILING": "FORM",
        "STATEMENT": "FORM",
        "TDS_STATEMENT": "FORM",
        # ACKNOWLEDGEMENT
        "ACKNOWLEDGEMENT": "ACKNOWLEDGEMENT",
        "ACKNOWLEDGMENT": "ACKNOWLEDGEMENT",
        "ACK": "ACKNOWLEDGEMENT",
        "RECEIPT": "ACKNOWLEDGEMENT",
        # ORDER
        "ORDER": "ORDER",
        "ASSESSMENT_ORDER": "ORDER",
        "ASSESSMENT ORDER": "ORDER",
        "PENALTY_ORDER": "ORDER",
        "PENALTY ORDER": "ORDER",
        "COURT_ORDER": "ORDER",
        "COURT ORDER": "ORDER",
        "JUDGEMENT": "ORDER",
        "JUDGMENT": "ORDER",
        # APPEAL
        "APPEAL": "APPEAL",
        "CIT_A": "APPEAL",
        "CIT_A_": "APPEAL",
        "CITA": "APPEAL",
        "CIT(A)": "APPEAL",
        "ITAT": "APPEAL",
        "TRIBUNAL": "APPEAL",
        # CERTIFICATE
        "CERTIFICATE": "CERTIFICATE",
        "TDS_CERTIFICATE": "CERTIFICATE",
        "FORM_16": "CERTIFICATE",
        "FORM 16": "CERTIFICATE",
        "FORM_16A": "CERTIFICATE",
        "FORM 16A": "CERTIFICATE",
        # INTIMATION
        "INTIMATION": "INTIMATION",
        "INTIMATION_143_1": "INTIMATION",
        "INTIMATION 143(1)": "INTIMATION",
        "U/S 143": "INTIMATION",
        # DEMAND
        "DEMAND": "DEMAND",
        "DEMAND_NOTICE": "DEMAND",
        "OUTSTANDING_DEMAND": "DEMAND",
        "OUTSTANDING DEMAND": "DEMAND",
        "LIABILITY": "DEMAND",
        # REFUND
        "REFUND": "REFUND",
        "REFUND_ORDER": "REFUND",
        "REFUND ORDER": "REFUND",
        # REGISTRATION
        "REGISTRATION": "REGISTRATION",
        "REG": "REGISTRATION",
        "GST_REGISTRATION": "REGISTRATION",
        "GST REGISTRATION": "REGISTRATION",
        "CIN": "REGISTRATION",
        "DIN": "REGISTRATION",
        # COMPLIANCE
        "COMPLIANCE": "COMPLIANCE",
        "FILING_PROOF": "COMPLIANCE",
        "FILING PROOF": "COMPLIANCE",
        "PROOF_OF_FILING": "COMPLIANCE",
        "PROOF OF FILING": "COMPLIANCE",
        "CONFIRMATION": "COMPLIANCE",
        # ASSESSMENT
        "ASSESSMENT": "ASSESSMENT",
        "SCRUTINY": "ASSESSMENT",
        "ASSESSMENT_REPORT": "ASSESSMENT",
        "ASSESSMENT REPORT": "ASSESSMENT",
        # CHALLAN
        "CHALLAN": "CHALLAN",
        "PAYMENT_CHALLAN": "CHALLAN",
        "PAYMENT CHALLAN": "CHALLAN",
        "PMT": "CHALLAN",
        "ITNS": "CHALLAN",
        # OTHER
        "OTHER": "OTHER",
    }

    # ------------------------------------------------------------------
    # FILENAME SIGNALS  — rescue when LLM returns OTHER
    # ------------------------------------------------------------------
    FILENAME_SIGNALS = {
        "NOTICE":          ["notice"],
        "REPLY":           ["reply", "drc01a", "drc-01a", "drc_01a", "response", "submission"],
        "FORM":            ["gstr", "itr", "26q", "24q", "return"],
        "ACKNOWLEDGEMENT": ["ack", "acknowledgement", "acknowledgment", "receipt"],
        "ORDER":           ["order", "judgement", "judgment"],
        "APPEAL":          ["appeal", "cit-a", "cita", "itat"],
        "CERTIFICATE":     ["certificate", "form16", "form-16"],
        "INTIMATION":      ["intimation", "143(1)", "143-1", "143_1"],
        "DEMAND":          ["demand", "liability", "outstanding"],
        "REFUND":          ["refund"],
        "REGISTRATION":    ["registration"],
        "COMPLIANCE":      ["compliance", "filing-proof"],
        "ASSESSMENT":      ["assessment", "scrutiny"],
        "CHALLAN":         ["challan", "pmt-", "itns"],
    }

    # ------------------------------------------------------------------
    # DOMAIN KEYWORD SIGNALS
    # ------------------------------------------------------------------
    DOMAIN_SIGNALS = {
        "GST": [
            "gstin", "gstr-1", "gstr-3b", "cgst", "sgst", "igst",
            "gst act", "form gst", "arn", "drc-01", "drc01", "drc 01",
        ],
        "IT": [
            "income tax", "pan", "assessment year", "cpc bangalore",
            "cit(a)", "itr", "section 143", "intimation u/s 143",
        ],
        "TDS": [
            "form 26q", "form 24q", "traces", "tds certificate",
            "tan", "form 16a", "form 16b",
        ],
        "ROC": [
            "companies act", "mca", "din", "cin",
            "registrar of companies", "roc filing", "form mgt", "form aoc",
        ],
    }

    def __init__(self):
        self.api_key = settings.OPENROUTER_API_KEY
        self.allowed_domains = ["GST", "IT", "TDS", "ROC", "OTHER"]

    # ==================================================================
    # PUBLIC ENTRY POINT
    # ==================================================================
    def classify_document(self, text: str, filename: str = "") -> dict:
        """
        Returns: { domain, sub_domain, confidence }

        Logic:
          - DOMAIN:     LLM if confidence >= 50, else rule-based keywords
          - SUB_DOMAIN: LLM if it gave a specific answer; filename as fallback
        """
        rule_domain = self._rule_based_domain(text, filename)
        llm_result  = self._llm_classification(text, filename)

        llm_domain     = llm_result["domain"]
        llm_sub        = llm_result["sub_domain"]
        llm_confidence = llm_result["confidence"]

        # DOMAIN resolution
        if llm_confidence >= 50:
            final_domain = llm_domain
        elif rule_domain != "OTHER":
            final_domain = rule_domain
        else:
            final_domain = llm_domain

        # SUB_DOMAIN resolution
        if llm_sub not in ("OTHER", "other", "", None):
            final_sub = llm_sub                          # LLM gave a real answer
        else:
            final_sub = self._filename_sub_domain(filename)  # rescue via filename

        # CONFIDENCE boost when rule-based saved the domain
        if llm_confidence < 50 and rule_domain != "OTHER" and final_domain == rule_domain:
            final_confidence = max(llm_confidence, 70)
        else:
            final_confidence = llm_confidence

        return {
            "domain":     final_domain,
            "sub_domain": final_sub,
            "confidence": final_confidence,
        }

    # ==================================================================
    # RULE-BASED DOMAIN SCORER
    # ==================================================================
    def _rule_based_domain(self, text: str, filename: str) -> str:
        combined = (filename + " " + text[:3000]).lower()
        scores = {d: 0 for d in self.DOMAIN_SIGNALS}
        for domain, keywords in self.DOMAIN_SIGNALS.items():
            for kw in keywords:
                if kw in combined:
                    scores[domain] += 1
        best = max(scores, key=scores.get)
        return best if scores[best] >= 2 else "OTHER"

    # ==================================================================
    # FILENAME-BASED SUB-DOMAIN RESCUE
    # ==================================================================
    def _filename_sub_domain(self, filename: str) -> str:
        fn = filename.lower()
        for sub, signals in self.FILENAME_SIGNALS.items():
            if any(s in fn for s in signals):
                return sub
        return "OTHER"

    # ==================================================================
    # SUB-DOMAIN NORMALIZATION
    # ==================================================================
    def _normalize_sub_domain(self, raw: str) -> str:
        if not raw:
            return "OTHER"
        # Normalize: uppercase, strip punctuation/parens to underscores
        key = raw.upper().strip()
        key = key.replace("(", "_").replace(")", "").replace("-", "_").replace(" ", "_")
        # Remove duplicate underscores
        while "__" in key:
            key = key.replace("__", "_")
        key = key.strip("_")

        # 1. Direct alias lookup
        if key in self.SUBDOMAIN_ALIASES:
            return self.SUBDOMAIN_ALIASES[key]
        # 2. Already canonical
        if key in self.CANONICAL_SUBDOMAINS:
            return key
        # 3. Partial match against canonical list
        for canonical in self.CANONICAL_SUBDOMAINS:
            if canonical in key:
                return canonical
        # 4. Partial match against alias keys
        for alias_key, canonical in self.SUBDOMAIN_ALIASES.items():
            norm_alias = alias_key.replace(" ", "_").replace("(", "_").replace(")", "").strip("_")
            if norm_alias in key or key in norm_alias:
                return canonical
        return "OTHER"

    # ==================================================================
    # DOMAIN NORMALIZATION
    # ==================================================================
    def _normalize_domain(self, raw: str) -> str:
        key = raw.upper().strip()
        for allowed in self.allowed_domains:
            if allowed in key:
                return allowed
        return "OTHER"

    # ==================================================================
    # LLM CLASSIFICATION
    # ==================================================================
    def _llm_classification(self, text: str, filename: str) -> dict:
        truncated_text = text[:4000]

        prompt = f"""You are an expert classifier for Indian tax and compliance documents.

Analyze the document and return exactly three fields as JSON:
  "domain"     - the tax/regulatory category
  "sub_domain" - the document type (use exact keyword from list below)
  "confidence" - integer 0-100

DOMAINS:
  GST   - Goods & Services Tax
  IT    - Income Tax
  TDS   - Tax Deducted at Source
  ROC   - Registrar of Companies / MCA
  OTHER - Anything else

SUB-DOMAINS (use exact uppercase keyword):
  NOTICE          Any notice from tax authority (show-cause, scrutiny, penalty notice, demand notice)
  REPLY           Taxpayer reply / response / submission to a notice (e.g. DRC-01A, written response)
  FORM            Official forms and returns (GSTR-1, GSTR-3B, ITR, Form 26Q, Form 24Q)
  ACKNOWLEDGEMENT Receipt or acknowledgement of a filing or submission
  ORDER           Orders issued by authorities (assessment order, penalty order, court order, judgement)
  APPEAL          Appeal filings (CIT(A), ITAT, tribunal petitions)
  CERTIFICATE     Issued certificates (TDS certificate, Form 16, Form 16A, registration certificate)
  INTIMATION      System-generated intimations (Section 143(1), GST auto-intimations)
  DEMAND          Demand / outstanding liability statements (arrears, demand raised)
  REFUND          Refund orders or refund-related documents
  REGISTRATION    Registration documents (GST registration, GSTIN allotment, CIN/DIN certificates)
  COMPLIANCE      Filing confirmations or compliance proof documents
  ASSESSMENT      Assessment reports or scrutiny workings
  CHALLAN         Payment challans (GST PMT-06, ITNS 280, TDS challan)
  OTHER           Does not fit any category above

RULES:
- Return ONLY valid JSON, no markdown, no explanation.
- Use the exact sub_domain keyword from the list (uppercase).
- Set confidence based on how clearly the document matches.
- Never guess — use OTHER if genuinely unclear.

File Name: {filename}

Document Text:
{truncated_text}

JSON only: {{"domain": "...", "sub_domain": "...", "confidence": 0}}"""

        payload = {
            "model": "openai/gpt-4o-mini",
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a precise Indian tax document classifier. "
                        "Return only valid JSON with domain, sub_domain, and confidence. "
                        "Never include explanations or markdown fences."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
        }

        url = "https://openrouter.ai/api/v1/chat/completions"
        fallback = {"domain": "OTHER", "sub_domain": "OTHER", "confidence": 0}

        for attempt in range(1, 4):
            try:
                response = requests.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=15,
                )

                if response.status_code != 200:
                    raise Exception(f"LLM HTTP {response.status_code}")

                choices = response.json().get("choices")
                if not choices:
                    raise Exception("No choices in LLM response")

                content = choices[0].get("message", {}).get("content", "").strip()

                print("=" * 50)
                print("LLM RAW OUTPUT:")
                print(content)
                print("=" * 50)

                # Parse JSON
                try:
                    result = json.loads(content)
                except json.JSONDecodeError:
                    match = re.search(r'\{.*?\}', content, re.DOTALL)
                    if match:
                        result = json.loads(match.group())
                    else:
                        raise ValueError("No JSON in LLM response")

                # Validate required fields
                if not all(k in result for k in ["domain", "sub_domain", "confidence"]):
                    return fallback

                conf = result.get("confidence")
                if not isinstance(conf, (int, float)):
                    return fallback

                # Normalize 0-1 float → 0-100 int
                if isinstance(conf, float) and 0.0 < conf <= 1.0:
                    conf = int(conf * 100)
                else:
                    conf = int(conf)

                if not (0 <= conf <= 100):
                    return fallback

                domain = self._normalize_domain(str(result.get("domain", "OTHER")))
                sub    = self._normalize_sub_domain(str(result.get("sub_domain", "OTHER")))

                normalized = {"domain": domain, "sub_domain": sub, "confidence": conf}

                print("NORMALIZED RESULT:")
                print(f"  domain:     {normalized['domain']}")
                print(f"  sub_domain: {normalized['sub_domain']}")
                print(f"  confidence: {normalized['confidence']}")
                print("=" * 50)

                return normalized

            except Exception as e:
                if attempt == 3:
                    print(f"LLM failed after 3 attempts: {e}")
                    return fallback
                time.sleep(2 ** (attempt - 1))