"""Convert structured JSON (doc_name + sections) to Markdown for RAG ingestion."""


def json_to_markdown(data: dict) -> str:
    # If a legal hierarchy exists, render that (preserves indentation + structure).
    if data.get("legal_structure"):
        title = data.get("doc_name", "Document")
        md = f"# {title}\n\n"
        if data.get("source", {}).get("type") == "LEGAL_BOOK":
            md += "_(Detected as legal book / act)_\n\n"
        md += _render_legal_node(data["legal_structure"], level=0)
        footnotes = data.get("footnotes") or []
        if footnotes:
            md += "\n\n---\n\n## Footnotes\n"
            for fn in footnotes:
                md += f"- {fn}\n"
        return md.strip() + "\n"

    # Default legacy rendering
    md = f"# {data.get('doc_name', 'Document')}\n\n"
    for section in data.get("sections", []):
        stitle = section.get("title", "")
        content = section.get("content", "")
        if stitle:
            md += f"## {stitle}\n"
        md += f"{content}\n\n"
    return md


def _render_legal_node(node: dict, level: int = 0) -> str:
    md = ""
    ntype = node.get("type")
    label = node.get("label")
    title = node.get("title")

    if ntype in ("chapter", "section"):
        heading = "##" if ntype == "chapter" else "###"
        line = " ".join([p for p in [label, title] if p])
        if line:
            md += f"{heading} {line}\n\n"
    elif ntype in ("subsection", "clause", "subclause"):
        indent = "  " * max(level - 2, 0)
        bullet = "-"
        line = " ".join([p for p in [label, title] if p])
        if line:
            md += f"{indent}{bullet} {line}\n"

    text = (node.get("text") or "").rstrip()
    if text:
        if ntype in ("subsection", "clause", "subclause"):
            indent = "  " * max(level - 2, 0)
            # indent paragraph under bullet
            for ln in text.splitlines():
                md += f"{indent}  {ln}\n"
        else:
            md += f"{text}\n\n"

    for child in node.get("children", []) or []:
        md += _render_legal_node(child, level=level + 1)

    return md
