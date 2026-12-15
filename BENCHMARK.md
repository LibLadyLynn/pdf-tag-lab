# Compare with Acrobat Auto-Tag

Goal: fewer manual corrections to reach the same verified accessibility quality,
with a reading experience independent of the PDF editor. Never call the tool
better based on a single easy page, a validator score, or the cases used to
write the code.

## Hold out a balanced set of synthetic documents

Include a scanned page with imperfect print, two columns with a full-width
heading and caption, figures where an icon is either decorative or functional,
a table with merged headers and explicit cell associations, a sidebar,
footnotes, and tagged material that should stay unchanged. Separate the fixture
used for development from the locked comparison set. Write down the expected
text, reading sequence, tag roles, figure meaning, and header associations
before testing either product. Use public-authorized or synthetic content only.

## Run a fair comparison

Use separate copies of identical inputs. Record the Acrobat version, local
model and versions, OCR settings, enabled cloud features, and what each workflow
does automatically. Give each a fair best-supported configuration. A second
reviewer should label results A/B where possible. First score the untouched
automatic outputs, then time the manual correction of each to the same rubric.

| Measure | Record for each version |
| --- | --- |
| OCR | Substitutions, missing and extra words against ground truth; log changed meaning separately |
| Reading order | Missed or repeated blocks and incorrect relative order; check visually and by ear |
| Tags | Wrong or missing roles, links, artifacts, and hierarchy |
| Figures | Missing/wrong meaning or descriptions for decorations |
| Tables | Data cells that announce missing or wrong headers, including merged headers |
| Repair time | Manual corrections and elapsed minutes to get to the same verified result |
| Regressions | Changed rendering, lost text or links, invalid tags, and newly introduced errors |

Set the release gate before running: materially lower median manual time, no
increase in meaningful errors on any input family, and no critical losses.
Report separate results for each family and count failures. Check with Acrobat,
PAC, and a screen reader; include someone who relies on assistive technology
before making claims about usability.

Separately test the reading view: ask keyboard and screen-reader users to open
a reading plan, adjust text size/contrast, follow a paragraph and stop read-aloud.
Record completion, errors, and what users got stuck on. The reading preview is
not evidence the PDF itself will sound the same in assistive technology.

No Acrobat head-to-head has been run yet.
