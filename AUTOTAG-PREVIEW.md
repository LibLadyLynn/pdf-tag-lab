# Auto-layout review preview

The PDF input remains unchanged. Layout proposals use typography and
coordinates, without model calls or a network connection. Automatic
mode chooses one or two columns independently per page. In this
preview, more complex structures are flagged or refused rather than
silently emitted as paragraphs. Numeric footers remain ordinary text
until a reviewer explicitly chooses Decorative page number.

## Reproduce the benchmark

See fixtures/autotag/ for four synthetic PDFs and the expected readings
and roles. From this package, install test requirements and run
\`python -m unittest discover -s tests -v\`. The three new tests exercise
expected title/abstract/column order, page-by-page layout and footer
behavior, and table/chart/equation safety gates. The earlier OCR and
review regression suites are also included. The 22-test cloud run
passed. The three unsupported semantic cases are not scored as passes
for accessibility. Acrobat head-to-head testing and PDF/UA validation
are still pending.

## Change scope

pilot.py, pilot.html, and layout.py are the only application files
changed or added. The local launcher, embedded Python, and OCR code
were preserved byte for byte. This keeps the existing app-local
Poppler/Tesseract setup reusable when overlaying the three files into
a copy of the corrected Windows OCR app.
