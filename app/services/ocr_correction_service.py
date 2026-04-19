import re
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class OCRRule:
    pattern: re.Pattern
    repl: str


class OCRCorrectionService:
    """OCR correction for legal/tax PDFs.

    Focus: high-precision, conservative substitutions that fix common OCR artifacts
    without rewriting the legal text.
    """

    def __init__(self):
        self.rules: list[OCRRule] = [
            # ordinal fixes: 22TM -> 22nd / 11TM -> 11th etc.
            OCRRule(re.compile(r"\b(\d{1,4})TM\b"), r"\1th"),
            OCRRule(re.compile(r"\b(\d{1,4})T\b"), r"\1th"),
            OCRRule(re.compile(r"\b(\d{1,4})M\b"), r"\1th"),
            # common misreads around "st/nd/rd/th"
            OCRRule(re.compile(r"\b(\d{1,4})\s*1!\b"), r"\1st"),
            OCRRule(re.compile(r"\b(\d{1,4})\s*l!\b", re.IGNORECASE), r"\1st"),
            OCRRule(re.compile(r"\b(\d{1,4})\s*2M\b"), r"\1nd"),
            OCRRule(re.compile(r"\b(\d{1,4})\s*3M\b"), r"\1rd"),
            # quotes normalization
            OCRRule(re.compile(r"[“”]"), '"'),
            OCRRule(re.compile(r"[‘’]"), "'"),
            # hyphen variants
            OCRRule(re.compile(r"[–—]"), "-"),
            # broken section symbol
            OCRRule(re.compile(r"§\s*"), "Section "),
            # fix spaced single-letter sequences (R A M -> RAM) cautiously (all caps, short)
            OCRRule(re.compile(r"\b([A-Z])\s+([A-Z])\s+([A-Z])\b"), r"\1\2\3"),
        ]

        # dictionary-like targeted fixes
        self.literal_fixes = {
            "G5T": "GST",
            "G S T": "GST",
            "lncome": "Income",
            "sectlon": "section",
            "Sectlon": "Section",
        }

    def correct(self, text: str) -> str:
        if not text:
            return ""
        for a, b in self.literal_fixes.items():
            text = text.replace(a, b)
        for rule in self.rules:
            text = rule.pattern.sub(rule.repl, text)
        return text

