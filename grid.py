"""Recognize one simple rectangular ruled grid on a page, or refuse."""
import math


def cells(lines, blocks):
    if len(lines) < 5 or len(lines) > 30:
        raise ValueError('Unsupported page content. A simple table needs a complete ruled grid.')
    xs=set(); ys=set(); v=[]; h=[]
    for (x,y),(xx,yy) in lines:
        if not all(math.isfinite(n) for n in (x,y,xx,yy)):
            raise ValueError('Invalid table coordinates.')
        if x==xx and y!=yy:
            v.append((x,min(y,yy),max(y,yy)));xs.add(x)
        elif y==yy and x!=xx:
            h.append((y,min(x,xx),max(x,xx)));ys.add(y)
        else:
            raise ValueError('Unsupported page content. Figures and diagonal lines require another workflow.')
    xs=sorted(xs);ys=sorted(ys,reverse=True)
    if (len(xs)<3 or len(ys)<3 or len(v)!=len(xs) or len(h)!=len(ys)
        or len(set(v))!=len(v) or len(set(h))!=len(h)):
        raise ValueError('Unsupported page content. Only a complete rectangular grid is supported.')
    full={x for x,a,b in v if (a,b)==(ys[-1],ys[0])}
    partial={x for x,a,b in v if (a,b)==(ys[-1],ys[1])}
    grouped=bool(partial)
    if (not {xs[0],xs[-1]}<=full or full|partial!=set(xs)
        or (grouped and len(ys)<4)):
        raise ValueError('Unsupported page content. Merges must be restricted to spans across the top header row.')
    top_columns=[i for i,x in enumerate(xs) if x in full]
    depth=2 if grouped else 1
    shortened=set()
    for y,a,b in h:
        if (a,b)==(xs[0],xs[-1]):
            continue
        edge=ys.index(y)
        if (a,b)!=(xs[1],xs[-1]) or not depth<edge<len(ys)-1:
            raise ValueError('Unsupported page content. Vertical merges must stay in the first body column.')
        shortened.add(edge)
    spans={}
    for ri in range(len(ys)-1):
        cols=top_columns if grouped and ri==0 else list(range(len(xs)))
        for ci,edge in zip(cols,cols[1:]):
            if ci==0 and ri in shortened:
                continue
            stop=ri+1
            if ci==0:
                while stop in shortened:
                    stop+=1
            spans[ri,ci]=(edge-ci,stop-ri)
    grid={}
    outside=[]
    for r in blocks:
        x,y,right,top=r['x'],r['y'],r['right'],r['y']+r['size']
        if top<ys[-1] or y>ys[0] or right<xs[0] or x>xs[-1]:
            outside.append(r)
            continue
        loc=[(ri,ci) for (ri,ci),(span,rowspan) in spans.items()
             for top_edge,bot,left,rt in [(ys[ri],ys[ri+rowspan],xs[ci],xs[ci+span])]
             if bot+1<y<top_edge-1 and left+1<x and right<rt-1
             and top <= top_edge+2]
        if len(loc)!=1 or loc[0] in grid:
            raise ValueError('Unsupported page content. Overlapping cell text or multiline table cells need manual tagging.')
        grid[loc[0]]=r
    if len(grid)!=len(spans):
        raise ValueError('Unsupported page content. Empty cells require manual tagging.')
    for (ri,ci),r in grid.items():
        r['table_cell']=[ri,ci]
        r['region']=f'Table row {ri+1}, column {ci+1}'
        r['table_header_depth']=depth
        r['table_span'],r['table_row_span']=spans[ri,ci]
        if r['table_row_span']>1:
            r['layout_note']=f'Confirm this row header applies to all {r["table_row_span"]} rows it spans.'
        if ri<depth:
            r['layout_note']='Confirm this is a column header.'
            if r['table_span']>1:
                r['layout_note']+=f' This group spans {r["table_span"]} columns.'

    return outside, list(grid[k] for k in sorted(grid))
