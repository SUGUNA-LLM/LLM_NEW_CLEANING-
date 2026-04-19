import re
from typing import Any, Dict, List, Optional


class LegalStructureService:
    """Detect legal hierarchy from cleaned text while preserving structure.

    Output shape is a tree of nodes with:
    - type: chapter|section|subsection|clause|subclause|paragraph
    - label: e.g. "CHAPTER IV", "Section 12", "(1)", "(a)", "(i)"
    - title: heading/title line when present
    - text: paragraph text directly under node
    - children: nested nodes
    """

    RE_CHAPTER = re.compile(r"^\s*(CHAPTER)\s+([IVXLC]+|\d+)\b\.?\s*(.*)$", re.IGNORECASE)
    RE_SECTION = re.compile(r"^\s*(?:Section|Sec\.?)\s+(\d+[A-Z]?)\.?\s*(.*)$", re.IGNORECASE)
    RE_SUBSECTION = re.compile(r"^\s*\((\d+)\)\s*(.*)$")
    RE_CLAUSE = re.compile(r"^\s*\(([a-z])\)\s*(.*)$")
    RE_SUBCLAUSE_ROMAN = re.compile(r"^\s*\(([ivxlcdm]+)\)\s*(.*)$", re.IGNORECASE)

    def parse(self, text: str) -> Dict[str, Any]:
        lines = [ln.rstrip() for ln in (text or "").splitlines()]
        # keep empty lines to preserve paragraph boundaries; but simplify long empties
        out_lines: List[str] = []
        blank_run = 0
        for ln in lines:
            if ln.strip() == "":
                blank_run += 1
                if blank_run <= 2:
                    out_lines.append("")
                continue
            blank_run = 0
            out_lines.append(ln)

        root: Dict[str, Any] = {"type": "document", "label": None, "title": None, "text": "", "children": []}
        stack: List[Dict[str, Any]] = [root]

        def push(node: Dict[str, Any], level: int):
            # ensure stack length is level+1 (root is level 0)
            while len(stack) > level + 1:
                stack.pop()
            stack[-1]["children"].append(node)
            stack.append(node)

        def add_text(ln: str):
            cur = stack[-1]
            if cur["text"]:
                cur["text"] += "\n" + ln
            else:
                cur["text"] = ln

        for ln in out_lines:
            if ln.strip() == "":
                add_text("")
                continue

            m = self.RE_CHAPTER.match(ln)
            if m:
                label = f"{m.group(1).upper()} {m.group(2).upper()}"
                title = (m.group(3) or "").strip() or None
                push({"type": "chapter", "label": label, "title": title, "text": "", "children": []}, level=1)
                continue

            m = self.RE_SECTION.match(ln)
            if m:
                label = f"Section {m.group(1)}"
                title = (m.group(2) or "").strip() or None
                push({"type": "section", "label": label, "title": title, "text": "", "children": []}, level=2)
                continue

            m = self.RE_SUBSECTION.match(ln)
            if m:
                label = f"({m.group(1)})"
                rest = (m.group(2) or "").strip()
                node = {"type": "subsection", "label": label, "title": None, "text": rest, "children": []}
                push(node, level=3)
                continue

            m = self.RE_CLAUSE.match(ln)
            if m:
                label = f"({m.group(1)})"
                rest = (m.group(2) or "").strip()
                node = {"type": "clause", "label": label, "title": None, "text": rest, "children": []}
                push(node, level=4)
                continue

            m = self.RE_SUBCLAUSE_ROMAN.match(ln)
            if m and len(m.group(1)) <= 6:
                label = f"({m.group(1).lower()})"
                rest = (m.group(2) or "").strip()
                node = {"type": "subclause", "label": label, "title": None, "text": rest, "children": []}
                push(node, level=5)
                continue

            add_text(ln)

        return root

