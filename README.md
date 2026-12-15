# PDF Tag Lab

> **Batch OCR caution:** A regression test found that PDFs with shared page-content streams can acquire duplicate or unintended searchable text in the exported copy. Do not use this OCR build on real or production PDFs. The original is not overwritten. The read-only Research Audit is unaffected.

An experimental offline tool for auditing long PDFs, reviewing reading order and tags, and adding searchable text to supported scans.

## Download the Windows pilot

- [Batch OCR and long-document Windows pilot](PDF-Tag-Lab-Batch-OCR-Windows.zip): extract the entire ZIP, then double-click `Open PDF Tag Lab.cmd`.
- [Complete source, synthetic fixtures, and tests](PDF-Tag-Lab-Batch-OCR-Source.zip): extract this archive for the full source tree rather than running from the partial file listing here.
- [Previous long-document preview](PDF-Tag-Lab-Long-Document-Windows.zip), retained for comparison.

First, try the included synthetic sample. Use **Download research audit** for a page-by-page checklist without modifying a PDF. Choose **Review selected PDF** for simple, untagged text PDFs only. Review each page’s order and tags; save progress if you need to stop.

For scans, install local **Poppler** and **Tesseract** with English language data and make both available on PATH. Choose **Make selected PDF searchable**. Leave the range blank for PDFs of 500 pages or fewer, or select up to 500 pages per run in PDFs of up to 1,000 pages and 80 MB. The downloaded copy keeps all pages. Use the page report to see which pages were recognized and which need review. OCR does not create accessibility tags. Ollama is optional for heading and paragraph suggestions in text review; OCR does not use Ollama.

## Limits

Only use synthetic or approved test documents. This is not an Acrobat plugin or an accessibility certification tool. It does not automatically remediate complex tables, figures, equations, mixed layouts, or existing tags. Windows launcher, Acrobat and screen-reader testing are still pending. Keep real documents, outputs, logs, and review files out of this repository.
