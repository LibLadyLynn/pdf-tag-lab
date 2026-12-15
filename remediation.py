"""Local OCR and explicitly approved fixes for an existing PDF structure tree."""
import csv
import hashlib
import io
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, TextStringObject


def ocr_page(source, page, language="eng"):
    """Return text and coordinates without writing any images or OCR text to disk."""
    reader = PdfReader(source)
    if reader.is_encrypted or not 1 <= page <= len(reader.pages):
        raise ValueError("Invalid page number or encrypted PDF.")
    if not re.fullmatch(r"[a-z0-9_]+(?:\+[a-z0-9_]+)*", language):
        raise ValueError("Use installed Tesseract language codes, such as eng or eng+deu.")
    if not all(shutil.which(x) for x in ("pdftoppm", "tesseract")):
        raise ValueError("Install Poppler (pdftoppm) and Tesseract first.")
    source = str(Path(source).resolve())
    rendered = subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page),
                               "-scale-to", "2400", "-singlefile", "-png", source],
                              capture_output=True, check=True, timeout=60).stdout
    recognized = subprocess.run(["tesseract", "stdin", "stdout", "-l", language, "tsv"],
                                input=rendered, capture_output=True, check=True, timeout=120).stdout
    rows = list(csv.DictReader(io.StringIO(recognized.decode("utf-8")), delimiter="\t"))
    dims = next((r for r in rows if r["level"] == "1"), None)
    page_box = reader.pages[page-1].mediabox
    points = ((float(page_box.width), float(page_box.height)) if reader.pages[page-1].rotation % 180 == 0
              else (float(page_box.height), float(page_box.width)))
    scale = (points[0]/int(dims["width"]), points[1]/int(dims["height"])) if dims else (1,1)
    groups = {}
    for r in rows:
        word = r.get("text", "").strip()
        if r["level"] != "5" or not word:
            continue
        key = tuple(r[k] for k in ("page_num", "block_num", "par_num", "line_num"))
        groups.setdefault(key, []).append(r)
    lines = []
    for words in groups.values():
        x, y = min(int(w["left"]) for w in words), min(int(w["top"]) for w in words)
        right = max(int(w["left"]) + int(w["width"]) for w in words)
        bottom = max(int(w["top"]) + int(w["height"]) for w in words)
        confidences = [float(w["conf"]) for w in words]
        lines.append({"text": " ".join(w["text"] for w in words),
                      "bbox_pixels": [x, y, right, bottom],
                      "bbox_points": [round(x*scale[0],2),round(y*scale[1],2),round(right*scale[0],2),round(bottom*scale[1],2)],
                      "lowest_word_confidence": round(min(confidences), 1)})
    return {"page": page, "language": language, "layout": "single", "origin": "top left (rendered page)",
            "mode": "OCR review only; no text layer was written", "lines": lines}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def children(n):
    k = n.get("/K")
    k = k.get_object() if k is not None else None
    return list(k) if isinstance(k, ArrayObject) else ([] if k is None else [k])


def tagged_root(reader):
    if reader.is_encrypted:
        raise ValueError("Encrypted PDF is not supported.")
    root = reader.trailer["/Root"]
    if "/StructTreeRoot" not in root:
        raise ValueError("An existing tag tree is required for this repair.")
    return root["/StructTreeRoot"]


def inspect_structure(source):
    raw = Path(source).read_bytes()
    structure = tagged_root(PdfReader(io.BytesIO(raw)))
    nodes, seen = [], set()
    stack = [(item, [i]) for i,item in reversed(list(enumerate(children(structure))))]
    while stack:
        ref,path = stack.pop()
        node = ref.get_object()
        if not isinstance(node, DictionaryObject) or "/S" not in node:
            continue
        if id(node) in seen:
            raise ValueError("Repeated structure object; review this PDF manually.")
        seen.add(id(node))
        nodes.append({"path": path, "role": str(node["/S"]), "has_alt": bool(node.get("/Alt"))})
        stack.extend((v,path+[i]) for i,v in reversed(list(enumerate(children(node)))))
    return {"sha256": digest(raw), "tags": nodes}


def locate(root, path):
    if not isinstance(path, list) or not path or len(path) > 100:
        raise ValueError("Use a nonempty tag path from inspect-structure.")
    node = root
    for i in path:
        ks = children(node)
        if type(i) is not int or not 0 <= i < len(ks):
            raise ValueError("Tag path is out of range.")
        node = ks[i].get_object()
        if not isinstance(node, DictionaryObject) or "/S" not in node:
            raise ValueError("Tag path does not point to a structure element.")
    return node


def apply_fixes(source, output, plan):
    source, output = Path(source), Path(output)
    if source.resolve() == output.resolve() or output.exists():
        raise ValueError("A repair must be written to a fresh PDF copy.")
    raw = source.read_bytes()
    if not isinstance(plan, dict) or plan.get("sha256") != digest(raw):
        raise ValueError("The repair plan does not match this version of the source PDF.")
    reader = PdfReader(io.BytesIO(raw), strict=True)
    tagged_root(reader)
    cat = reader.trailer["/Root"]
    if "/AcroForm" in cat or "/Perms" in cat:
        raise ValueError("Signed, restricted, or form PDFs require manual review.")
    operations = plan.get("operations")
    if not isinstance(operations, list) or not 1 <= len(operations) <= 100:
        raise ValueError("A plan must contain 1–100 approved operations.")
    writer = PdfWriter(clone_from=reader)
    tree = writer.root_object["/StructTreeRoot"]
    # Resolve all original paths before changing the order.
    targets, seen = [], set()
    for op in operations:
        if not isinstance(op, dict):
            raise ValueError("Invalid repair operation.")
        path = op.get("path")
        node = locate(tree, path)
        key = tuple(path)
        if key in seen:
            raise ValueError("Only one repair per tag path is supported.")
        seen.add(key)
        operation = op.get("type")
        if operation == "figure_alt":
            alt = op.get("alt")
            if node.get("/S") != "/Figure" or not isinstance(alt,str) or not 1 <= len(alt.strip()) <= 1000 or any(ord(c) < 32 for c in alt):
                raise ValueError("Use figure_alt on a Figure with a valid description.")
            targets.append((node, NameObject("/Alt"), TextStringObject(alt.strip())))
        elif operation == "reorder":
            ks, order = node.get("/K"), op.get("order")
            allowed = ("/H1", "/H2", "/H3", "/H4", "/H5", "/H6", "/P", "/Figure")
            if (node.get("/S") not in ("/Document", "/Sect")
                or not isinstance(ks, ArrayObject)
                or not isinstance(order,list) or len(order) != len(ks)
                or any(type(i) is not int for i in order)
                or sorted(order) != list(range(len(ks)))):
                raise ValueError("Reorder must be a full permutation of siblings under Document or Sect.")
            old_order = [v.get_object() for v in ks]
            if not all(isinstance(v,DictionaryObject) and "/S" in v for v in old_order):
                raise ValueError("This tag mixes leaf content and child tags; review manually.")
            # Complex siblings stay fixed, e.g. a Table or a nested Sect.
            if any(old_order[i]["/S"] not in allowed or old_order[j]["/S"] not in allowed
                   for i,j in enumerate(order) if i != j):
                raise ValueError("Only simple headings, paragraphs, and figures can change position.")
            targets.append((node, NameObject("/K"), ArrayObject([ks[i] for i in order])))
        else:
            raise ValueError("Unknown repair operation.")
    for node, name, value in targets:
        node[name] = value
    buf = io.BytesIO()
    writer.write(buf)
    copy = PdfReader(io.BytesIO(buf.getvalue()), strict=True)
    tagged_root(copy)
    if len(copy.pages) != len(reader.pages):
        raise ValueError("Page count changed unexpectedly; no output saved.")
    with output.open("xb") as f:
        f.write(buf.getvalue())
    return len(targets)


def _run(cmd, data, timeout):
    return subprocess.run(cmd, input=data, capture_output=True, check=True, timeout=timeout).stdout


def _poppler_text_pages(pdf, maximum_bytes=16*1024*1024):
    # Poppler extracts fonts natively. Avoid rebuilding Tesseract's very large
    # GlyphLessFont Unicode table in Python on every page of a dense scan.
    text = _run(["pdftotext", "-raw", "-enc", "UTF-8", "-", "-"], pdf, 120)
    if len(text) > maximum_bytes:
        raise ValueError("OCR text exceeds the validation limit. Try a smaller document.")
    parts = text.decode("utf-8").split("\f")
    if parts and not parts[-1].strip():
        parts.pop()
    return [" ".join(page.split()) for page in parts]


def _mask_live_words(ppm, native, page_width, page_height):
    """Blank only selectable word rectangles in a disposable OCR raster."""
    header = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255[\n ]", ppm)
    if not header:
        raise ValueError("Unexpected Poppler raster format. No output saved.")
    width, height = map(int, header.groups())
    if len(ppm) - header.end() != width * height * 3:
        raise ValueError("Unexpected Poppler raster size. No output saved.")
    buf = bytearray(ppm)
    for word in native:
        x0, y0, x1, y1 = (float(word.attrib[k]) for k in ("xMin", "yMin", "xMax", "yMax"))
        if not (0 <= x0 < x1 <= page_width and 0 <= y0 < y1 <= page_height):
            raise ValueError("Native word positions need manual review; no output saved.")
        left = max(0, int(x0 * width / page_width) - 2)
        top = max(0, int(y0 * height / page_height) - 2)
        right = min(width, int(x1 * width / page_width) + 3)
        bottom = min(height, int(y1 * height / page_height) + 3)
        white = bytes([255]) * (right - left) * 3
        for y in range(top, bottom):
            offset = header.end() + (y * width + left) * 3
            buf[offset:offset + len(white)] = white
    return bytes(buf)


MAX_OCR_DOCUMENT_PAGES = 1000
MAX_OCR_RUN_PAGES = 500


def _isolate_merge_resources(page):
    """pypdf merges into nested resource containers in place; none may be shared."""
    original = page.get("/Resources")
    current = DictionaryObject(dict(original.get_object())) if original is not None else DictionaryObject()
    for name in ("/ExtGState","/ColorSpace","/Pattern","/Shading","/XObject",
                 "/Font","/Properties","/ProcSet"):
        resource = current.get(name)
        target = resource.get_object() if resource is not None else None
        if isinstance(target, DictionaryObject):
            current[NameObject(name)] = DictionaryObject(dict(target))
        elif isinstance(target, ArrayObject):
            current[NameObject(name)] = ArrayObject(list(target))
    page[NameObject("/Resources")] = current


def _isolate_merge_contents(writer, page):
    """pypdf replaces existing indirect streams; never merge into a shared ref."""
    original = page.get_contents()
    if original is not None:
        copy = DecodedStreamObject()
        copy.set_data(original.get_data())
        page[NameObject("/Contents")] = writer._add_object(copy)


def ocr_selection(count, ranges):
    """Parse a bounded 1-based selection like 1-30, 110, 400-425."""
    if not 1 <= count <= MAX_OCR_DOCUMENT_PAGES:
        raise ValueError(f"OCR accepts documents of 1 to {MAX_OCR_DOCUMENT_PAGES} pages.")
    if not ranges or not ranges.strip():
        if count > MAX_OCR_RUN_PAGES:
            raise ValueError(f"Select up to {MAX_OCR_RUN_PAGES} pages per run, e.g. 1-{MAX_OCR_RUN_PAGES}.")
        return list(range(1, count + 1))
    if len(ranges) > 2048:
        raise ValueError("Page selection is too long.")
    selected = set()
    for pair in ranges.split(","):
        match = re.fullmatch(r"\s*([0-9]{1,4})(?:\s*-\s*([0-9]{1,4}))?\s*", pair)
        if not match:
            raise ValueError("Use page numbers and ranges, e.g. 1-30, 110, 400-425.")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= count:
            raise ValueError(f"Page selection must be within 1–{count}, in ascending ranges.")
        selected.update(range(first, last + 1))
        if len(selected) > MAX_OCR_RUN_PAGES:
            raise ValueError(f"Select up to {MAX_OCR_RUN_PAGES} pages per run.")
    return sorted(selected)


def searchable_bytes(source_raw, language="eng", pages=None, *, progress=None):
    """Add invisible OCR text to simple image and mixed pages in an untagged copy."""
    from pypdf.generic import ContentStream
    if not re.fullmatch(r"[a-z0-9_]+(?:\+[a-z0-9_]+)*", language):
        raise ValueError("Use installed Tesseract language codes, such as eng or eng+deu.")
    if not all(shutil.which(cmd) for cmd in ("tesseract", "pdftoppm", "pdftotext")):
        raise ValueError("Install Tesseract and Poppler first.")
    reader = PdfReader(io.BytesIO(source_raw), strict=True)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDFs are not supported.")
    catalog = reader.trailer["/Root"]
    if any(k in catalog for k in ("/StructTreeRoot", "/AcroForm", "/Perms")):
        raise ValueError("Tagged, signed, or form PDFs require a separate workflow.")
    count = len(reader.pages)
    selected = sorted(set(pages)) if pages is not None else ocr_selection(count, "")
    if (not 1 <= count <= MAX_OCR_DOCUMENT_PAGES or not selected or
        any(type(n) is not int or not 1 <= n <= count for n in selected) or len(selected) > MAX_OCR_RUN_PAGES):
        raise ValueError(f"Select up to {MAX_OCR_RUN_PAGES} valid page numbers per run.")
    writer = PdfWriter(clone_from=reader)
    added, mixed, skipped = [], [], {}
    expected_ocr = {}
    for idx, n in enumerate(selected):
        if progress is not None:
            progress(idx, len(selected), n, len(added))
        page = reader.pages[n-1]
        native_text = (page.extract_text() or "").strip()
        rect = list(map(float, page.mediabox))
        if (page.rotation or page.get("/Annots") or "/StructParents" in page
                or list(map(float,page.cropbox)) != rect or rect[0:2] != [0,0]
                or float(page.get("/UserUnit",1)) != 1 or not all(40 <= v <= 1750 for v in rect[2:])):
            skipped[n] = "nonstandard geometry or interactive content; review manually"
            continue
        resources = page.get("/Resources")
        resources = resources.get_object() if resources is not None else {}
        xobjects = resources.get("/XObject")
        xobjects = xobjects.get_object() if xobjects is not None else {}
        simple_images = bool(xobjects) and all(str(x.get_object().get("/Subtype")) == "/Image" for x in xobjects.values())
        ops = ContentStream(page.get_contents(),reader).operations
        if native_text and not xobjects:
            skipped[n] = "existing text layer"
            continue
        # Avoid mixing with preexisting OCR or marked/form content.
        if (not simple_images or any(op in (b"BDC", b"BMC", b"INLINE IMAGE")
             or (op == b"Tr" and int(args[0]) != 0) for args, op in ops)):
            skipped[n] = "not a supported image or mixed page"
            continue
        if not native_text and any(op in (b"Tj", b"TJ", b"'", b'"') for _, op in ops):
            skipped[n] = "text exists but could not be read safely"
            continue
        # Copy only this page to a disposable in-memory PDF for Poppler. Avoid
        # repeatedly piping the entire long document and never rasterize it all.
        single = PdfWriter()
        single.add_page(page)
        raster_input = io.BytesIO()
        single.write(raster_input)
        page_pdf = raster_input.getvalue()
        img = _run(["pdftoppm","-r","240","-singlefile","-"], page_pdf, 60)
        if native_text:
            xml = _run(["pdftotext", "-bbox", "-", "-"], page_pdf, 60)
            words = ET.fromstring(xml).findall(".//{*}word")
            # Cross-check independent extraction before masking. Missing glyphs
            # could otherwise be OCR'd again and silently duplicate existing text.
            norm = lambda s: "".join(s.split())
            from collections import Counter
            if not words or Counter(norm(native_text)) != Counter(norm("".join(w.text or "" for w in words))):
                skipped[n] = "selectable text did not match independent extraction; review manually"
                continue
            img = _mask_live_words(img, words, rect[2], rect[3])
        overlay_raw = _run(["tesseract","stdin","stdout","-l",language,"--dpi","240",
                            "-c","textonly_pdf=1","pdf"], img, 120)
        overlay_text = _poppler_text_pages(overlay_raw)
        recognized_text = overlay_text[0] if len(overlay_text) == 1 else ""
        if not recognized_text:
            skipped[n] = "no legible text recognized"
            continue
        overlay = PdfReader(io.BytesIO(overlay_raw),strict=True).pages[0]
        if native_text:
            recognized = recognized_text.casefold()
            old = " ".join(native_text.casefold().split())
            if old and old in " ".join(recognized.split()):
                skipped[n] = "possible duplicate text; review manually"
                continue
        over_ops = ContentStream(overlay.get_contents(),overlay.pdf).operations
        # Require every text-paint operation to use invisible text render mode.
        mode = 0
        for args, op in over_ops:
            if op == b"Tr": mode = int(args[0])
            if op in (b"Tj",b"TJ",b"\x27",b"\x22") and mode != 3:
                raise ValueError("Unexpected visible overlay. No output saved.")
        if any(op in (b"Do",b"INLINE IMAGE",b"S",b"s",b"f",b"F",b"f*",b"B",b"B*",b"b",b"b*",b"sh")
               for _,op in over_ops):
            raise ValueError("Unexpected graphics in OCR overlay. No output saved.")
        ow, oh = float(overlay.mediabox.width), float(overlay.mediabox.height)
        tw, th = rect[2:4]
        if not ow or not oh or abs(ow/tw-1)>0.02 or abs(oh/th-1)>0.02:
            raise ValueError("OCR page does not match original dimensions. No output saved.")
        target = writer.pages[n-1]
        _isolate_merge_resources(target)
        _isolate_merge_contents(writer, target)
        target.merge_transformed_page(overlay,(tw/ow,0,0,th/oh,0,0),over=True)
        added.append(n)
        expected_ocr[n] = recognized_text
        if native_text:
            mixed.append(n)
    if progress is not None:
        progress(len(selected), len(selected), None, len(added))
    report = {"total_pages":count,"selected_pages":selected,"ocr_pages":added,"mixed_pages":mixed,"skipped":skipped,"saved":False,
              "mode":"searchable OCR copy only; does not create accessibility tags"}
    if not added:
        return None, report
    buf=io.BytesIO()
    writer.write(buf)
    data = buf.getvalue()
    result=PdfReader(io.BytesIO(data),strict=True)
    if len(result.pages) != count:
        raise ValueError("Output page count changed. No output saved.")
    verified = _poppler_text_pages(data)
    if len(verified) != count or any(verified[n-1].count(expected_ocr[n]) != 1 for n in added):
        raise ValueError("Could not verify the new searchable text. No output saved.")
    for n in mixed:
        orig = (reader.pages[n-1].extract_text() or "").strip()
        before = " ".join(orig.split())
        after = verified[n-1]
        if not before or after.count(before) != 1 or after == before:
            raise ValueError("Mixed-page text could not be verified. No output saved.")
    return data, report


def searchable_copy(source, output, language="eng", pages=None):
    """Write a separate, non-overwriting copy if supported OCR content was added."""
    source, output = Path(source), Path(output)
    if source.resolve() == output.resolve() or output.exists():
        raise ValueError("OCR output must be a new file.")
    result, report = searchable_bytes(source.read_bytes(), language, pages)
    if result is None:
        return report
    with output.open("xb") as stream:
        stream.write(result)
    report["saved"]=True
    return report
