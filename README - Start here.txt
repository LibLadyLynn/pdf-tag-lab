PDF TAG LAB: LONG DOCUMENT OCR PILOT

Windows: extract the entire ZIP, then double-click Open PDF Tag Lab.cmd.
The Python runtime is bundled. Local Poppler (pdftoppm, pdftotext) and
Tesseract (English data) must be installed and on PATH for new OCR.
The two bundled PDF samples can be inspected without those tools.

TO MAKE A SUPPORTED SCAN SEARCHABLE
1. Select a local PDF, up to 80 MB and 1,000 pages.
2. Under Find text in scans, leave the page box blank for a document of
   up to 500 pages. Or enter a selection such as 1-30, 110, 400-425.
3. Click Make selected PDF searchable and leave the window open. The
   progress display updates while processing. Cancel stops after the
   current page and does not produce a partial file.
4. Open the separate downloaded PDF. It retains all pages, even those
   outside the range. The OCR report lists added, unchanged and mixed pages.
5. For a second range, use the latest searchable copy as the input so it
   retains OCR from the first range. Your original is never overwritten.

TRY THE 425-PAGE TEST
Run OCR on fixtures/Long-Document-OCR-Test.pdf or inspect the bundled
Long-Document-OCR-Searchable.pdf. It has 422 selectable pages and three
actual scanned or mixed pages:
- Page 24: The acetate sleeve is kept in box twelve.
- Page 212: Read the training notice before handling slides.
- Page 425: Return the index cards before leaving.
The existing headings on pages 212 and 425 should each appear only once.
Run on the cloud through the local app API; Windows launch, Acrobat and
NVDA reading-order and heading-navigation checks were not run.

WHAT THIS DOES NOT DO
The new layer makes text searchable, not accessibility-tagged. It does
not certify PDF/UA or create correct reading order for complex papers,
tables, formulas or figures. Tagged, signed, encrypted and form PDFs
are rejected by this OCR path. Unsupported pages are left untouched and
listed in the report. Use the separate read-only audit, or the tagged
export for uncomplicated selectable text. For actual documents, inspect
the OCR and the PDF with a screen reader before relying on it.

This revision isolates shared page content streams before adding OCR or tags.

Row-span preview: Download and extract the row-span Windows ZIP linked
from README.md. To inspect the tagged result without running the pilot,
open PDF Tag Lab - Row Span Sample.pdf in desktop Acrobat. Windows NVDA
announced North for 16 and the Central row for 18. See
GROUPED-TABLE-PREVIEW.md for the limits.
