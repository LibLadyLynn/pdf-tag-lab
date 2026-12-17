"""Conservative, entirely local reading order for plain text blocks."""
from collections import Counter
import re
from statistics import median


def propose(blocks, requested, bbox):
    left_edge, bottom, right_edge, top = map(float, bbox)
    mid = (left_edge + right_edge) / 2
    height = top - bottom
    sort = lambda r: (-r['y'], r['x'], r['start'])
    body_size = Counter(r['size'] for r in blocks).most_common(1)[0][0]
    footer_line = bottom + min(75, height * .095)
    foot = [r for r in blocks if r['y'] < footer_line]
    content = [r for r in blocks if r['y'] >= footer_line]
    # Never move a low body block based on position alone; need a visible gap.
    if not content or not foot or min(r['y'] for r in content)-max(r['y'] for r in foot) < max(20, 2*body_size):
        content, foot = blocks, []
    for r in foot:
        r['region'] = 'Page bottom'
        r['layout_note'] = 'Check whether this is a footnote, footer or page number. It is kept as text at the end.'
        if re.fullmatch(r'(?:Page\s+)?[0-9]{1,5}',r['text'].strip(),re.I):
            r['suggested_role'] = 'Artifact'
    left = [r for r in content if r['right'] <= mid - 5]
    right = [r for r in content if r['x'] >= mid + 5]
    ls, rs = {r['id'] for r in left}, {r['id'] for r in right}
    middle = [r for r in content if r['id'] not in ls and r['id'] not in rs]
    paired = sum(any(abs(l['y'] - r['y']) <= max(6,body_size*.55) for l in left) for r in right)
    span_overlap = bool(left and right and
        min(max(l['y'] for l in left),max(r['y'] for r in right)) >=
        max(min(l['y'] for l in left),min(r['y'] for r in right)) + body_size)
    right_indents = sorted(r['x'] for r in right)
    left_indents = sorted(l['x'] for l in left)
    stable_starts = bool(left_indents and right_indents and
         sum(abs(x-median(left_indents))<=38 for x in left_indents) >= len(left_indents)*.7 and
         sum(abs(x-median(right_indents))<=38 for x in right_indents) >= len(right_indents)*.7)
    plausible = len(left) >= 2 and len(right) >= 2 and paired >= 2 and span_overlap and stable_starts
    # Three or more text runs on two or more aligned rows can be a table.
    crowded = sum(sum(abs(r['y']-s['y'])<=3 for s in content)>=3 for r in content)
    page_note = ''
    if crowded >= 6:
        page_note = 'Possible table or three columns. Verify the grid and reading order; this tool cannot tag a table.'
        for r in content:
            r['blocked_semantics'] = True
    if requested == 'auto' and not plausible and len(right) >= 2 and not page_note:
        page_note = 'Right-side text present; columns are ambiguous. Check order against the PDF.'
    if requested != 'two' and not (requested == 'auto' and plausible):
        ordered = sorted(content,key=sort) + sorted(foot,key=sort)
        if page_note:
            ordered[0]['page_note'] = page_note
        return ordered
    if not left or not right:
        raise ValueError('Could not find both columns.')
    ordered = []
    pending = []
    middle_ids = {r['id'] for r in middle}
    def flush():
        for label, ids in (('Left column',ls),('Right column',rs)):
            for r in pending:
                if r['id'] in ids:
                    r['region'] = label
                    ordered.append(r)
        pending.clear()
    for r in sorted(content,key=sort):
        if r['id'] in middle_ids:
            flush()
            r['region'] = 'Across columns'
            if abs(r['size']-body_size) < 3 or any(abs(r['y']-b['y']) <= 3 for b in left+right):
                r['layout_note'] = 'This block crosses the gutter near column text. Verify its position before export.'
            ordered.append(r)
        else:
            pending.append(r)
    flush()
    ordered.extend(sorted(foot,key=sort))
    if page_note:
        ordered[0]['page_note'] = page_note
    return ordered
