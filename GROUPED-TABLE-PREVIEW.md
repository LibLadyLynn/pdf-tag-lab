# Grouped Table Preview

Local, explicit review can now export a rectangular ruled grid with
horizontal merged cells in its first header row and a second row of
column headings. Each cell contains one selectable text object.
Review each header and, if appropriate, the entire first body column
as row headings. An optional numbered caption stays associated.
The PDF output contains TH with ColSpan as appropriate, scoped row and
column headings and explicit IDs/Headers measured against physical
columns; the source graphics and original file are preserved.

Try fixtures/autotag/06-grouped-table.pdf. Mark Branch group, 2026
visits, Branch, Spring and Autumn as Column header, then Central and
North as Row header, and select Table caption for the numbered caption.
After approval, open the exported copy. 18 belongs to Central,
2026 visits, and Autumn. This is not a guarantee of PDF/UA or NVDA
speech; test using the intended PDF reader and assistive technology.

First-column row headers can also span multiple body rows in a ruled table.
Try fixtures/autotag/08-rowspan-table.pdf: after reviewing the headers,
28 is associated with Central, 2026 visits, and Autumn. A spanning cell
must be confirmed as a row header before export. In a manual test of
the tagged sample in Adobe Acrobat on Windows, NVDA announced North
for 16 and the Central row for 18. This test covered those row headers
on this sample only.

Other vertical or body merges, split/repeated-header continuations,
empty/nonselectable/multiline cells, and unrestricted complex layouts
are not supported. An explicitly marked or same-number continuation
is refused; a visually unstated continuation may be indistinguishable
from separate tables and must be checked by the reviewer.
Try fixtures/autotag/07-continued-table.pdf for the refusal.

On Windows, extract the entire ZIP and open Open PDF Tag Lab.cmd.
For an existing working raster/semantic setup, first make a copy,
then overlay pilot.py, pilot.html and grid.py. Keep your launcher and
OCR dependencies. Source tests run with:
python -m unittest discover -s tests -v
