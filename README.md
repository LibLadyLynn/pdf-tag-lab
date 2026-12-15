# PDF Tag Lab

A local PDF accessibility pilot for reviewing tags, reading order, and OCR.

**Windows quick start:** download [the portable Windows pilot](PDF-Tag-Lab-Windows-Pilot.zip), extract the entire ZIP, and open `Open PDF Tag Lab.cmd`. Click **Try the sample** before using any other PDF. Ollama is optional for suggested tags; OCR instead needs local Poppler and Tesseract. Use only synthetic or otherwise approved test files.

The app exports a new copy after review. OCR adds searchable text, not accessibility tags. This is an experimental tool, not an accessibility or PDF/UA certification. Windows launch, Acrobat, and screen-reader checks are still pending.

[Full source archive, tests, and synthetic fixtures](PDF-Tag-Lab-Source.zip) · [Benchmark plan](BENCHMARK.md)

## Mixed-page OCR update

The separate searchable-copy command and pilot now support simple mixed pages. They mask selectable text in a temporary raster before local OCR, so an existing heading is not repeated. Use a supported untagged document. The copy is searchable, not automatically tagged. See the included synthetic test and Start Here file for the acceptance checks.


A local prototype for PDF accessibility review. The first target is heading, paragraph, figure and simple table tags in the right reading order. The example is synthetic. This is not an Adobe plugin, a PDF/UA validator, or a tool approved for any institution's documents.

## Try it on a synthetic PDF

Use Python 3.10+ in a virtual environment. Installing these dependencies requires access to an approved package source. Once installed, the demo and audit do not need internet access.

```console
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe taglab.py demo artifacts
.venv\Scripts\python.exe taglab.py audit artifacts/sample-tagged.pdf
```

On macOS/Linux use `.venv/bin/python` in place of `.venv\Scripts\python.exe`. Open both files in Acrobat Pro and inspect **Accessibility tags**. The second file has a real PDF structure tree, with H1 → H2 → paragraph → figure → table. The paragraph deliberately occurs before the headings in the underlying page drawing instructions. Verify that the reader instead follows tag order. The figure has alt text and the simple table has column-header scope. The PDF should look the same before and after.

The `demo` command only writes copies of the generated sample. It never takes a user's PDF as a writing target. The `audit` command can read an existing local PDF without rewriting it or exporting page text; it reports structural clues and what still needs human review. A PDF with tags can still be inaccessible.

The separate `order` command proposes a **text-line review plan** for a simple one- or two-column page, using bounding boxes instead of the sequence in which the PDF paints the page:
```console
python taglab.py order artifacts/sample-before.pdf --page 1 --layout single --include-text
```
Switch to `--layout two` for a two-column page with a clear center gutter. Omit `--include-text` to return only coordinates. This is a review aid. It does not integrate figures, tables, links, or captions into the reading order of an arbitrary PDF and does not write tags.

## Optional: try a local model

For an initial experiment use a local model you've already downloaded (not a cloud tag), an authorized computer, and a synthetic file. Start Ollama bound to loopback in local-only mode. See [Ollama's instructions for disabling cloud features](https://docs.ollama.com/faq#how-do-i-disable-ollama-s-cloud-features). For private documents use institutional approval and a managed environment with outbound traffic disabled. The app checks only the loopback server and reported model metadata; it cannot attest that a separately running server is configured safely. Neither the prototype nor a private GitHub repo makes use of an institutional PDF authorized.

```console
python taglab.py propose artifacts/sample-before.pdf --page 1 --model YOUR_EXACT_LOCAL_TAG
```

This opt-in command passes at most 24 extracted lines from one page to the loopback server and returns suggested text roles as JSON. It does not send page images, use OCR, fix reading order, classify table cells, propose figure descriptions, or write into the PDF. It refuses redirects and does not use proxy environment settings. Treat anything derived from a real PDF, including diagnostic output and model logs, as sensitive. Keep PDFs, outputs, and logs outside the source checkout; never upload them or put them in Git history.

## What to prove before using it for remediation

1. **Reading order first.** Build a bounding-box and marked-content map, then make the proposed order editable. Test on two columns, sidebars, alternating exercises and answer text, captions, running headers, links, and symbols. Recheck rendered output and the text layer; listen on a screen reader.
2. **Meaningful figures, not all images.** Use a local vision model only as a drafting aid with a cropped image and needed context. Review every description against the page, especially charts, phonetic symbols, and functional listening icons.
3. **Table semantics.** Test merged and multilevel headers, header associations, and diagrams within cells. Check that a screen reader announces the correct headers with data. Don't convert a real table into a single figure.
4. **Approval gate.** Preview every change and only write to a new copy. Preserve links, bookmarks, language, and visual appearance. Record approved changes locally. Use the institution's own checklist with Acrobat Pro, PAC, and screen-reader spot checks; never treat a model or automated checker as sign-off.

References: [Adobe Reading Order tool](https://helpx.adobe.com/acrobat/using/touch-reading-order-tool-pdfs.html) and [W3C PDF reading order technique](https://www.w3.org/WAI/WCAG22/Techniques/pdf/PDF3).

## Tests

```console
python -m unittest discover -s tests -v
```

Tests check tag order vs. drawing order, the parent tree, figure alt text, table-header scope, the local API contract using a simulated server, and overwrite protection. Live Ollama behavior, Acrobat display, PAC, and screen-reader behavior are not covered by this test suite.

## Edit the suggested reading order

Open `order-review.html` directly in Chrome, Edge, or another modern browser. The page includes a synthetic plan so you can try the keyboard-friendly Move up and Move down buttons without a PDF. To review your own plan, save the output of the `order` command as a local JSON file, open it from the review page, and save a new reviewed JSON file. No information is sent to a server. This still does not write the plan into a real PDF.

## OCR and careful repairs to existing tags

Install Poppler (`pdftoppm`) and Tesseract with the language packs you need from an approved source. OCR reads a scanned page into text plus coordinates and confidence for review; it does **not** insert searchable text or tags into the PDF.

```console
python taglab.py ocr input.pdf --page 1 --language eng
python taglab.py inspect-structure input.pdf
python taglab.py fix input.pdf approved-changes.json reviewed-copy.pdf --reviewed
```

The inspection report gives a SHA-256 fingerprint and zero-based paths through the existing tag tree. Copy the fingerprint into your reviewed JSON plan's `sha256` property. In its `operations` array, an entry such as `{"type":"figure_alt","path":[0,3],"alt":"Arrow marking the start of the trail."}` updates the alt text of an existing Figure. An entry such as `{"type":"reorder","path":[0],"order":[0,2,1,3,4]}` changes the order of simple existing sibling tags; the numbers list their original positions in the new order. Those paths are examples for the synthetic fixture, not a general prescription. Complex siblings including tables stay in place. Review everything before applying; an approved plan can still be wrong. Signed/forms PDFs and mismatched fingerprints are rejected. Always validate the copy in Acrobat and with assistive technology.

The reading-order HTML exports a **text line plan**, not an approved tag repair plan. Never treat OCR confidence, model labels, PDF structure checks, or a successful repair as accessibility sign-off.

## Searchable scans and reading view

Run `python taglab.py searchable-copy input.pdf output.pdf` to add invisible,
locally recognized text to supported scan pages. Existing text pages are skipped.
Use `--page 1 --page 3` to select pages. The original is never intentionally
overwritten. Review the recognized text for errors; searchable is not the same
as tagged or PDF/UA-conformant. This mode does not process existing tagged,
signed, form, or encrypted files.

The reading-order page can also open the JSON produced by the one-page `ocr`
command. It shows the reviewed sequence with adjustable text and a warm
background option. Read-aloud requires an installed matching offline system
voice; no remote voice is selected. On a device without one, use the screen
reader. The reader is an aid for reviewing order, not a replacement for
checking an actual PDF in Acrobat.

See `BENCHMARK.md` for the test protocol against Acrobat Auto-Tag.

## Start the local pilot from source

Install the dependencies from this repository in your virtual environment, then run `python pilot.py`. Load the bundled sample before testing your own approved files. The Windows command file is for the separately packaged pilot with its bundled runtime. Ollama is optional and must already be running locally with a downloaded model to use suggestions.
