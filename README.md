# PDF Tag Lab

An experimental offline tool for auditing PDFs, reviewing reading order and tags, and adding searchable text to supported scans.

## Try the row-span preview on Windows

1. Download the [Row Span Preview for Windows](PDF-Tag-Lab-Row-Span-Windows.zip) and extract the whole ZIP.
2. Double-click `Open PDF Tag Lab.cmd`. To try the export, open `fixtures/autotag/08-rowspan-table.pdf` from the extracted folder, choose **Detect per page** and **Review selected PDF**, then confirm the roles and export a separate copy. See the [table review instructions](GROUPED-TABLE-PREVIEW.md).

The [tagged sample](PDF%20Tag%20Lab%20-%20Row%20Span%20Sample.pdf) can be opened directly in desktop Adobe Acrobat. In a manual Windows NVDA check, cell **16** announced **North** and cell **18** announced the **Central** row. That confirms the row-header behavior on this sample, not full screen-reader or PDF/UA compliance.

## Run from source

Download and extract the [complete source and synthetic test fixtures](PDF-Tag-Lab-Row-Span-Source.zip). With Python 3.10 or later, install `requirements.txt` in a virtual environment, then run `python pilot.py`. Run the test suite with `python -m unittest discover -s tests -v`.

The app can propose reading order and review certain ruled tables, standalone raster figures, and simple formulas. Review each proposed tag and any spoken description before export. The research audit is read-only. To make supported scans searchable, install local Poppler and Tesseract with English language data and put them on PATH. OCR does not create accessibility tags. Ollama is optional for simple text suggestions.

## Limits

This is a pilot, not an Acrobat plugin or a certification tool. Complex or continued tables, arbitrary layouts, and unsupported elements still need manual review. Use synthetic or approved test documents only. Keep real documents, logs, exported copies, and local review files out of the repository.
