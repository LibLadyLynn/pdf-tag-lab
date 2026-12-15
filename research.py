"""Read-only page triage. Findings are clues, not accessibility certification."""
from collections import Counter
from html import escape
from pypdf import PdfReader

MAX_PAGES = 1000
MAX_PAGE_CONTENT = 8_000_000
LABELS = {
    "no_text": "No selectable text: OCR or blank-page review",
    "image": "Image, inline image, or form: review figures, captions, and alt text",
    "graphics": "Vector marks: check for charts, tables, or equations",
    "columns": "Possible columns: verify reading order",
    "math": "Possible math: review notation and reading order",
    "annotations": "Links or annotations: review focus and link labels",
    "no_structure": "No page structure reference detected",
    "geometry": "Rotated or nonstandard page",
    "limited": "Content stream too large to inspect",
    "unreadable": "Page could not be fully inspected; review manually",
}

def triage(source):
    reader = PdfReader(source, strict=True)
    if reader.is_encrypted:
        raise ValueError("Choose an unencrypted PDF for the research audit.")
    pages = len(reader.pages)
    if not 1 <= pages <= MAX_PAGES:
        raise ValueError(f"Research audit accepts 1 to {MAX_PAGES} pages.")
    root = reader.root_object
    tagged = "/StructTreeRoot" in root
    rows = []
    for index in range(pages):
        flags = set()
        try:
            p = reader.pages[index]
            if p.get("/Annots"): flags.add("annotations")
            if "/StructParents" not in p: flags.add("no_structure")
            if p.rotation or p.cropbox != p.mediabox: flags.add("geometry")
            contents = p.get_contents()
            if contents is not None and len(contents.get_data()) > MAX_PAGE_CONTENT:
                flags.add("limited")
            else:
                ops = Counter(op for _, op in contents.operations) if contents is not None else {}
                if any(ops.get(k, 0) for k in (b"Do", b"INLINE IMAGE")): flags.add("image")
                if any(ops.get(k, 0) for k in (b"S",b"s",b"f",b"f*",b"B",b"B*",b"sh")):
                    flags.add("graphics")
                xs = []
                def visit(text, cm, tm, font, size):
                    if len(text.strip()) >= 12 and len(xs) < 2048:
                        xs.append(float(tm[4])*float(cm[0])+float(tm[5])*float(cm[2])+float(cm[4]))
                plain = p.extract_text(visitor_text=visit) or ""
                if not plain.strip(): flags.add("no_text")
                if any(c in plain for c in "∑∫√≤≥≠±∂∇≈∞"): flags.add("math")
                mid = (float(p.mediabox.left)+float(p.mediabox.right))/2
                if sum(v < mid-20 for v in xs) >= 3 and sum(v >= mid for v in xs) >= 3:
                    flags.add("columns")
        except Exception:
            flags.add("unreadable")
        rows.append((index+1, sorted(flags)))
    return tagged, rows

def report_html(source):
    tagged, rows = triage(source)
    out = ["<!doctype html><html lang='en'><meta charset='utf-8'>",
           "<meta name='viewport' content='width=device-width, initial-scale=1'>",
           "<title>Research PDF audit</title><style>body{font:1rem/1.5 system-ui;max-width:56rem;margin:auto;padding:1rem}table{border-collapse:collapse}th,td{text-align:left;padding:.4rem;border:1px solid #777}</style>",
           "<main><h1>Research PDF audit</h1>",
           f"<p>Pages inspected: {len(rows)}. Document structure tree: {'present' if tagged else 'not detected'}.</p>",
           "<p>This report records structural clues only. No PDF was changed, no model was called, and no document text was included. Unflagged pages still need review.</p>",
           "<h2>Page-by-page review</h2><table><caption>Potential accessibility issues by page</caption><thead><tr><th scope='col'>Page</th><th scope='col'>Review flags</th></tr></thead><tbody>"]
    for n, flags in rows:
        msg = "; ".join(LABELS[f] for f in flags) or "No heuristic flags; verify manually"
        out.append(f"<tr><th scope='row'>{n}</th><td>{escape(msg)}</td></tr>")
    out.append("</tbody></table></main></html>")
    return "\n".join(out).encode("utf-8")
