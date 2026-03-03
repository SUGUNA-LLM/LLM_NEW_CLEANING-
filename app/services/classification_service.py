import requests
import json
from app.config import settings


class ClassificationService:

    def __init__(self):
        self.api_key = settings.OPENROUTER_API_KEY

        self.allowed_domains = ["GST", "IT", "TDS", "ROC", "OTHER"]
        self.allowed_subdomains = [
            "NOTICE",
            "REPLY",
            "FORM",
            "ACKNOWLEDGEMENT",
            "ORDER",
            "INTIMATION",
            "OTHER"
        ]

        # -------------------------------
        # DOMAIN SIGNAL MAP (Balanced)
        # -------------------------------
        self.domain_signals = {
            "GST": [
                "gstin", "gstr-1", "gstr-3b", "cgst", "sgst",
                "igst", "gst act", "form gst", "arn"
            ],
            "IT": [
                "income tax", "pan", "assessment year",
                "cpc bangalore", "cit(a)", "itr",
                "section 143", "intimation u/s 143"
            ],
            "TDS": [
                "form 26q", "form 24q", "traces",
                "tds certificate", "tan",
                "form 16a", "form 16b"
            ],
            "ROC": [
                "companies act", "mca", "din",
                "cin", "registrar of companies",
                "roc filing", "form mgt", "form aoc"
            ]
        }

    # ==========================================================
    # PUBLIC METHOD
    # ==========================================================
    def classify_document(self, text: str, filename: str = "") -> dict:

        rule_domain = self._rule_based_domain(text, filename)

        llm_result = self._llm_classification(text, filename)

        # -------------------------------------------------------
        # DECISION ENGINE
        # -------------------------------------------------------

        # If LLM confidence high → trust LLM
        if llm_result["confidence"] >= 80:
            return llm_result

        # If rule-based confident but LLM weak → use rule
        if rule_domain != "OTHER" and llm_result["confidence"] < 50:
            return {
                "domain": rule_domain,
                "sub_domain": llm_result["sub_domain"],
                "confidence": 65
            }

        return llm_result

    # ==========================================================
    # RULE BASED DOMAIN SCORING
    # ==========================================================
    def _rule_based_domain(self, text, filename):

        combined = (filename + " " + text[:3000]).lower()

        scores = {domain: 0 for domain in self.domain_signals}

        for domain, keywords in self.domain_signals.items():
            for keyword in keywords:
                if keyword in combined:
                    scores[domain] += 1

        # Get max scoring domain
        max_domain = max(scores, key=scores.get)

        if scores[max_domain] >= 2:
            return max_domain

        return "OTHER"

    # ==========================================================
    # LLM CLASSIFICATION
    # ==========================================================
    def _llm_classification(self, text, filename):

        truncated_text = text[:4000]

        prompt = f"""
You are a strict Indian tax document classifier.

Classify into one domain:
GST, IT, TDS, ROC, OTHER

Classify into one sub-domain:
NOTICE, REPLY, FORM, ACKNOWLEDGEMENT, ORDER, INTIMATION, OTHER

Return STRICT JSON only.
Confidence must be integer between 0 and 100.

File Name:
{filename}

Document:
{truncated_text}

Return:
{{
  "domain": "...",
  "sub_domain": "...",
  "confidence": integer
}}
"""

        response = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": "openai/gpt-4o-mini",
                "messages": [
                    {"role": "system", "content": "You classify tax documents precisely."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0
            }
        )

        if response.status_code != 200:
            return {
                "domain": "OTHER",
                "sub_domain": "OTHER",
                "confidence": 0
            }

        try:
            content = response.json()["choices"][0]["message"]["content"]
            result = json.loads(content)
        except:
            return {
                "domain": "OTHER",
                "sub_domain": "OTHER",
                "confidence": 0
            }

        # Normalize confidence
        conf = result.get("confidence", 0)

        if isinstance(conf, float) and conf <= 1:
            conf = int(conf * 100)

        result["confidence"] = int(conf)

        if result.get("domain") not in self.allowed_domains:
            result["domain"] = "OTHER"

        if result.get("sub_domain") not in self.allowed_subdomains:
            result["sub_domain"] = "OTHER"

        return result