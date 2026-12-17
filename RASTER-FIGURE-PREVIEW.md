# Raster Figure preview

The app does not interpret charts, detect values or generate descriptions.
A reviewer examines the original PDF, selects Raster figure and confirms
the description. The output tags only the original image draw as Figure,
using a single MCID and checked Alt. The visible caption stays adjacent
as a separate paragraph, outside the Figure, so it isn't replaced by the
alternate description.

An isolated, axis-aligned draw of a single simple RGB or grayscale image
with no text overlap and a numbered selectable caption below is required.
The app rejects vector charts, Form XObjects, masks, rotations, skew,
repeated image use, missing captions and scans. See the synthetic sample
and unit tests; no institutional or patron files are included.

The OCR code and bundled Windows runtime are unchanged. Verification
includes matching raster bytes/rendered appearance and structure, not a
native Windows, Acrobat, NVDA or PDF/UA claim.
