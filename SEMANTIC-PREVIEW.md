# Semantic tagging preview

The local editor creates real Formula and simple Table structure only
after review. A standalone simple ASCII equation receives a Formula
element with a human-confirmed Alt attached to its actual text object.
There is no automatic rewriting or inference of the math.

A strictly bounded, one-grid-per-page recognizer maps the text object
in each cell. Export writes Table, TR, TH and TD; the opt-in caption
becomes Caption, grid strokes remain visible artifacts, headers are
scoped, and data cells reference stable header IDs in the IDTree.
Merged or unsupported grids are refused rather than approximated.

Run `python -m unittest discover -s tests -v`. Synthetic cases verify
structure, exact text extraction, marked-content binding and geometry
by comparing rendered images on a system with Poppler. This is not a
PDF/UA conformance validation, Acrobat/NVDA round trip, or parity claim.
The embedded Windows runtime and existing OCR code were not changed.

See README - Start here.txt for the Windows launch and example steps.
