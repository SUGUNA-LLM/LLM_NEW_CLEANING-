import requests
import json
import re
import time
from app.config import settings


class ClassificationService:

    LLM_UNAVAILABLE = "__LLM_DOWN__"

    CANONICAL_SUBDOMAINS = [
        "NOTICE","REPLY","FORM","ACKNOWLEDGEMENT","ORDER","APPEAL",
        "CERTIFICATE","INTIMATION","DEMAND","REFUND","REGISTRATION",
        "COMPLIANCE","ASSESSMENT","CHALLAN","OTHER",
    ]

    SUBDOMAIN_ALIASES = {
        "NOTICE":"NOTICE","SHOW_CAUSE_NOTICE":"NOTICE","SHOW CAUSE NOTICE":"NOTICE",
        "SCN":"NOTICE","SCRUTINY_NOTICE":"NOTICE","LEGAL_NOTICE":"NOTICE",

        "REPLY":"REPLY","RESPONSE":"REPLY","SUBMISSION":"REPLY","OBJECTION":"REPLY",

        "FORM":"FORM","GSTR":"FORM","ITR":"FORM","26Q":"FORM","24Q":"FORM",
        "RETURN":"FORM","STATEMENT":"FORM",

        "ACKNOWLEDGEMENT":"ACKNOWLEDGEMENT","ACKNOWLEDGMENT":"ACKNOWLEDGEMENT",
        "ACK":"ACKNOWLEDGEMENT","RECEIPT":"ACKNOWLEDGEMENT",

        "ORDER":"ORDER","ASSESSMENT_ORDER":"ORDER","PENALTY_ORDER":"ORDER",
        "COURT_ORDER":"ORDER","JUDGEMENT":"ORDER","JUDGMENT":"ORDER",

        "APPEAL":"APPEAL","CITA":"APPEAL","CIT(A)":"APPEAL","ITAT":"APPEAL",

        "CERTIFICATE":"CERTIFICATE","TDS_CERTIFICATE":"CERTIFICATE",
        "FORM_16":"CERTIFICATE","FORM_16A":"CERTIFICATE",

        "INTIMATION":"INTIMATION","INTIMATION_143_1":"INTIMATION",

        "DEMAND":"DEMAND","DEMAND_NOTICE":"DEMAND","OUTSTANDING_DEMAND":"DEMAND",

        "REFUND":"REFUND","REFUND_ORDER":"REFUND",

        "REGISTRATION":"REGISTRATION","GST_REGISTRATION":"REGISTRATION",
        "CIN":"REGISTRATION","DIN":"REGISTRATION",

        "COMPLIANCE":"COMPLIANCE","FILING_PROOF":"COMPLIANCE",

        "ASSESSMENT":"ASSESSMENT","SCRUTINY":"ASSESSMENT",

        "CHALLAN":"CHALLAN","PAYMENT_CHALLAN":"CHALLAN","ITNS":"CHALLAN","PMT":"CHALLAN",

        "OTHER":"OTHER",
    }

    FILENAME_SIGNALS = {
        "NOTICE":["notice"],
        "REPLY":["reply","drc01a","drc-01a","response","submission"],
        "FORM":["gstr","itr","26q","24q","return"],
        "ACKNOWLEDGEMENT":["ack","acknowledgement","receipt"],
        "ORDER":["order","judgement","judgment"],
        "APPEAL":["appeal","cit-a","itat"],
        "CERTIFICATE":["certificate","form16"],
        "INTIMATION":["intimation","143(1)"],
        "DEMAND":["demand","liability","outstanding"],
        "REFUND":["refund"],
        "REGISTRATION":["registration"],
        "COMPLIANCE":["compliance"],
        "ASSESSMENT":["assessment","scrutiny"],
        "CHALLAN":["challan","pmt","itns"],
    }

    DOMAIN_SIGNALS = {
        "GST":[
            "gstin","gstr-1","gstr-3b","cgst","sgst","igst",
            "gst act","form gst","arn","drc-01","drc01"
        ],
        "IT":[
            "income tax","pan","assessment year",
            "cpc bangalore","cit(a)","itr","section 143"
        ],
        "TDS":[
            "form 26q","form 24q","traces","tds certificate",
            "tan","form 16a"
        ],
        "ROC":[
            "companies act","mca","din","cin",
            "registrar of companies","form mgt"
        ],
    }

    # ADDED FROM SECOND CODE (SAFE ADDITION)
    SUBDOMAIN_RULE_SIGNALS = {
        "NOTICE":["notice","show cause","scn"],
        "REPLY":["reply","response","submission","drc-01a"],
        "FORM":["gstr","itr","26q","24q"],
        "ACKNOWLEDGEMENT":["acknowledgement","receipt"],
        "ORDER":["order","judgement"],
        "APPEAL":["appeal","itat","cit(a)"],
        "CERTIFICATE":["certificate","form 16"],
        "INTIMATION":["intimation","143(1)"],
        "DEMAND":["demand","outstanding"],
        "REFUND":["refund"],
        "REGISTRATION":["registration","gstin allotment"],
        "COMPLIANCE":["compliance","filing proof"],
        "ASSESSMENT":["assessment","scrutiny"],
        "CHALLAN":["challan","itns","pmt"],
    }

    def __init__(self):
        self.api_key = settings.OPENROUTER_API_KEY
        self.allowed_domains = ["GST","IT","TDS","ROC","OTHER"]

    # ==========================================================
    # MAIN CLASSIFICATION (UPDATED SAFELY)
    # ==========================================================

    def classify_document(self, text: str, filename: str = "", force_type: str = None) -> dict:
        """
        Classify document and handle forced classification for Legal Books.
        """
        if force_type == "book":
            return {
                "domain": "LEGAL",
                "sub_domain": "BOOK",
                "confidence": 100,
                "forced": True,
                "rule_domain": "LEGAL",
            }

        rule_domain = self._rule_based_domain(text, filename)
        rule_sub = self._rule_based_sub_domain(text, filename)

        llm_result = self._llm_classification(text, filename)

        if llm_result.get("llm_failed"):
            final_domain = rule_domain if rule_domain != "OTHER" else "OTHER"
            final_sub = rule_sub if rule_sub != "OTHER" else self._filename_sub_domain(filename)
            final_confidence = 60 if final_domain != "OTHER" else 0
            return {
                "domain": final_domain,
                "sub_domain": final_sub,
                "confidence": final_confidence,
                "llm_failed": True,
                "rule_domain": rule_domain,
            }

        llm_domain = llm_result["domain"]
        llm_sub = llm_result["sub_domain"]
        llm_confidence = llm_result["confidence"]

        # DOMAIN logic (LLM boost)
        if llm_confidence >= 50:
            final_domain = llm_domain
        elif rule_domain != "OTHER":
            final_domain = rule_domain
        else:
            final_domain = llm_domain

        # SUBDOMAIN logic (LLM → RULE → FILENAME)
        if llm_sub not in ("OTHER", "other", "", None):
            final_sub = llm_sub
        elif rule_sub != "OTHER":
            final_sub = rule_sub
        else:
            final_sub = self._filename_sub_domain(filename)

        # confidence boost
        if llm_confidence < 50 and rule_domain != "OTHER" and final_domain == rule_domain:
            final_confidence = max(llm_confidence, 70)
        else:
            final_confidence = llm_confidence

        return {
            "domain": final_domain,
            "sub_domain": final_sub,
            "confidence": final_confidence,
            "rule_domain": rule_domain,
        }

    # ==========================================================
    # RULE DOMAIN
    # ==========================================================

    def _rule_based_domain(self,text,filename):

        combined=(filename+" "+text[:3000]).lower()
        scores={d:0 for d in self.DOMAIN_SIGNALS}

        for domain,keywords in self.DOMAIN_SIGNALS.items():
            for kw in keywords:
                if kw in combined:
                    scores[domain]+=1

        best=max(scores,key=scores.get)

        return best if scores[best]>=2 else "OTHER"

    # ==========================================================
    # ADDED RULE SUBDOMAIN ENGINE
    # ==========================================================

    def _rule_based_sub_domain(self,text,filename):

        combined=(filename+" "+text[:3000]).lower()
        scores={s:0 for s in self.SUBDOMAIN_RULE_SIGNALS}

        for sub,keywords in self.SUBDOMAIN_RULE_SIGNALS.items():
            for kw in keywords:
                if kw in combined:
                    scores[sub]+=1

        best=max(scores,key=scores.get)

        return best if scores[best]>=1 else "OTHER"

    # ==========================================================
    # FILENAME RESCUE
    # ==========================================================

    def _filename_sub_domain(self,filename):

        fn=filename.lower()

        for sub,signals in self.FILENAME_SIGNALS.items():
            if any(s in fn for s in signals):
                return sub

        return "OTHER"

    # ==========================================================
    # NORMALIZATION
    # ==========================================================

    def _normalize_sub_domain(self,raw):

        if not raw:
            return "OTHER"

        key=raw.upper().strip()
        key=key.replace("(","_").replace(")","").replace("-","_").replace(" ","_")

        while "__" in key:
            key=key.replace("__","_")

        key=key.strip("_")

        if key in self.SUBDOMAIN_ALIASES:
            return self.SUBDOMAIN_ALIASES[key]

        if key in self.CANONICAL_SUBDOMAINS:
            return key

        for canonical in self.CANONICAL_SUBDOMAINS:
            if canonical in key:
                return canonical

        return "OTHER"

    def _normalize_domain(self,raw):

        key=raw.upper().strip()

        for allowed in self.allowed_domains:
            if allowed in key:
                return allowed

        return "OTHER"

    # ==========================================================
    # LLM CLASSIFICATION (UNCHANGED)
    # ==========================================================

    def _llm_classification(self,text,filename):

        truncated_text=text[:4000]

        prompt=f"""
Return JSON:

{{"domain":"GST|IT|TDS|ROC|OTHER",
"sub_domain":"NOTICE|REPLY|FORM|ACKNOWLEDGEMENT|ORDER|APPEAL|CERTIFICATE|INTIMATION|DEMAND|REFUND|REGISTRATION|COMPLIANCE|ASSESSMENT|CHALLAN|OTHER",
"confidence":0}}

File:{filename}

Text:
{truncated_text}
"""

        payload={
            "model":"openai/gpt-4o-mini",
            "messages":[
                {"role":"system","content":"Return JSON only"},
                {"role":"user","content":prompt}
            ],
            "temperature":0
        }

        url="https://openrouter.ai/api/v1/chat/completions"

        for attempt in range(1, 4):

            try:

                response=requests.post(
                    url,
                    headers={
                        "Authorization":f"Bearer {self.api_key}",
                        "Content-Type":"application/json"
                    },
                    json=payload,
                    timeout=15
                )

                if response.status_code!=200:
                    raise Exception("LLM HTTP Error")

                content=response.json()["choices"][0]["message"]["content"]

                try:
                    result=json.loads(content)
                except Exception:
                    match=re.search(r'\{.*?\}',content,re.DOTALL)
                    if not match:
                        raise Exception("No JSON in response")
                    result=json.loads(match.group())

                conf=int(result.get("confidence",0))

                domain=self._normalize_domain(result.get("domain","OTHER"))
                sub=self._normalize_sub_domain(result.get("sub_domain","OTHER"))

                return {"domain": domain, "sub_domain": sub, "confidence": conf}

            except Exception as e:

                if attempt == 3:
                    print("LLM failed:", e)
                    return {
                        "domain": self.LLM_UNAVAILABLE,
                        "sub_domain": "OTHER",
                        "confidence": 0,
                        "llm_failed": True,
                    }

                time.sleep(2 ** (attempt - 1))