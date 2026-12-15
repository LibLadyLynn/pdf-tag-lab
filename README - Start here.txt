PDF TAG LAB PILOT
=================
This test build keeps the original PDF unchanged. The normal tagging
feature still accepts simple text-only PDFs. The separate OCR feature
makes supported scans searchable; it does not create accessibility tags.

GET STARTED ON WINDOWS
1. Extract the whole ZIP to a new folder.
2. Double-click Open PDF Tag Lab.cmd. Keep the window open while using
   the app. The bundled 64-bit Intel/AMD Windows Python handles the app.
3. Click Try the sample to review headings, paragraphs and reading order.
   Confirm your choices before downloading a separate tagged copy.
4. Close the launch window to end the session.

TEST THE MIXED-PAGE OCR FIX
1. This optional feature requires local Tesseract (English data) and Poppler
   tools (pdftoppm and pdftotext) installed and discoverable on PATH. A
   freshly opened launcher picks up PATH changes. Use an approved machine.
   No Ollama model is needed for OCR.
2. Click Try the mixed OCR sample, or select fixtures/Mixed-Page-OCR-Test.pdf
   and choose Make selected PDF searchable. The input stays on this computer.
3. Open Searchable-OCR-copy.pdf and try these searches:
   - page 1: Return the audio player by Friday at 6 p.m.
   - page 2: Renew online twice before the due date.
   - The selectable heading Winter borrowing guide should occur once.
4. The ZIP also contains a pre-generated Searchable OCR Sample.pdf, so you
   can inspect the result immediately without installing the OCR tools.
   Keep the original to compare page appearance and verify searches.
5. Treat OCR as a starting point. Review text accuracy and confirm tags and
   screen-reader order separately. Existing tagged, signed and form PDFs
   are rejected by the OCR feature rather than being rewritten.

OPTIONAL MODEL SUGGESTIONS
Use an installed local Ollama with a downloaded model, e.g. llama3.2:3b.
The model only suggests tags in the text-only workflow. It does not set
reading order or change your selected tags. Review before exporting.

PILOT LIMITS
Up to eight pages and 5 MB. OCR is designed for straightforward image
pages and pages mixing ordinary selectable text with scanned text. It
skips unsupported content rather than assuming every page can be fixed.
No figures, tables or scanned text are tagged by this build. It is not a
PDF/UA certification tool. Use synthetic or approved test material only.
The mixed OCR download endpoints were tested on the cloud computer.
Windows launch, browser clicks, Acrobat and NVDA still need hands-on tests.
