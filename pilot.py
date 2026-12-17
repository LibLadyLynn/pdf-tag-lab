"""Local review-and-export pilot for simple text-only PDFs."""
import hashlib
import io
import json
import re
import secrets
import sys
import threading
import webbrowser
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, BooleanObject, ContentStream, DecodedStreamObject, NameObject, NumberObject, TextStringObject
from taglab import obj, name, ollama
from remediation import searchable_bytes, ocr_selection
from research import report_html, MAX_PAGES
from layout import propose
from grid import cells
from figure import arrange, locate
from pypdf._codecs.core_font_metrics import CORE_FONT_METRICS

ROLES = ('H1', 'H2', 'H3', 'P', 'Artifact', 'Formula', 'TH', 'TD', 'Caption', 'Figure')
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS_PER_PAGE = 160
MAX_LONG_BYTES = 80 * 1024 * 1024
HERE = Path(__file__).resolve().parent
OUTSIDE = {b'cm', b'q', b'Q'}
INSIDE = {b'Tf',b'TL',b'Tm',b'Td',b'TD',b'T*',b'Tc',b'Tw',b'Tz',b'Ts',b'Tj',b'TJ'}

def scan(data, layout):
    if layout not in ('auto','single','two'):
        raise ValueError('Choose automatic, one-column, or two-column layout.')
    reader = PdfReader(io.BytesIO(data), strict=True)
    if reader.is_encrypted:
        raise ValueError('Encrypted PDFs are not supported.')
    root = reader.trailer['/Root']
    if any(k in root for k in ('/StructTreeRoot','/MarkInfo','/AcroForm','/Perms','/OpenAction','/AA','/Names','/Collection','/OCProperties','/Outlines')):
        raise ValueError('This pilot does not retag existing tags, forms, signed or interactive PDFs, bookmarks, or layers.')
    if not 1 <= len(reader.pages) <= MAX_PAGES:
        raise ValueError(f'Text-tag review accepts 1 to {MAX_PAGES} compatible pages.')
    rows, streams = [], []
    captions_seen=set()
    for p, page in enumerate(reader.pages):
        if page.rotation or any(k in page for k in ('/Annots','/AA','/StructParents','/Group')) or bool(page.get('/Trans', {})):
            raise ValueError(f'Page {p+1}: linked, rotated or interactive content needs manual review.')
        resources = page.get('/Resources', {}).get_object()
        if any(k in resources for k in ('/ExtGState','/Pattern','/Properties','/Shading')):
            raise ValueError(f'Page {p+1}: images, graphics or advanced effects need manual review.')
        stream = page.get_contents()
        if stream is None or len(stream.get_data()) > 1_000_000:
            raise ValueError(f'Page {p+1}: no supported text stream.')
        figure=locate(page,resources,stream.operations) if '/XObject' in resources else None
        figure_row=None
        active, size, text, point, blocks = None, 0, None, None, []
        charspace, wordspace, stretch, widths, extent = 0, 0, 100, None, 0
        lines, strokes, stroke = [], [], None
        for i, (args, op) in enumerate(stream.operations):
            if figure and figure[0]-2 <= i <= figure[0]+1:
                if active is not None or stroke is not None:
                    raise ValueError(f'Page {p+1}: raster figure overlaps another content object.')
                if i==figure[0]:
                    figure_row={'id':len(rows)+1,'page':p+1,'start':i,'end':i,'box':figure[1],
                                'text':'Raster figure (check the original PDF)','figure_candidate':True}
                    rows.append(figure_row)
                continue
            if stroke is not None or (active is None and op==b'n' and not args):
                if stroke is None:
                    stroke=[i,None,None]
                    continue
                if op==b'm' and i==stroke[0]+1 and len(args)==2:
                    stroke[1]=tuple(map(float,args));continue
                if op==b'l' and i==stroke[0]+2 and len(args)==2:
                    stroke[2]=tuple(map(float,args));continue
                if op==b'S' and i==stroke[0]+3 and not args:
                    lines.append(tuple(stroke[1:]));strokes.append((stroke[0],i));stroke=None;continue
                raise ValueError(f'Page {p+1}: unsupported page content. Only straight ruled table borders can be tagged.')
            if op == b'BT' and active is None:
                active, text, point = i, None, None
            elif op == b'ET' and active is not None:
                if text is not None:
                    blocks.append({'id':len(rows)+1,'page':p+1,'start':active,'end':i,
                                  'x':point[0], 'y':point[1], 'right':point[0]+extent,'size':size,'text':text})
                    rows.append(blocks[-1])
                active = None
            elif active is None and op in OUTSIDE:
                if op == b'cm' and list(args) != [1,0,0,1,0,0]:
                    raise ValueError(f'Page {p+1}: transformed content needs manual review.')
            elif active is not None and op in INSIDE:
                if op == b'Tf':
                    size = float(args[1])
                    font = resources['/Font'][args[0]]
                    if (str(font.get('/BaseFont')) not in ('/Helvetica','/Helvetica-Bold','/Times-Roman','/Times-Bold','/Courier','/Courier-Bold')
                        or font.get('/Encoding') not in (None,'/WinAnsiEncoding') or '/ToUnicode' in font):
                        raise ValueError(f'Page {p+1}: unsupported font encoding.')
                    widths = CORE_FONT_METRICS[str(font['/BaseFont']).lstrip('/')].character_widths
                if op == b'Tc': charspace = float(args[0])
                if op == b'Tw': wordspace = float(args[0])
                if op == b'Tz': stretch = float(args[0])
                if op == b'Tm':
                    if list(args[:4]) != [1,0,0,1] or text is not None:
                        raise ValueError(f'Page {p+1}: transformed or compound text block.')
                    point = [float(v) for v in args[4:6]]
                if op in (b'Td',b'TD') or (op == b'T*' and text is None):
                    raise ValueError(f'Page {p+1}: relative or multiline text needs manual review.')
                if op in (b'Tj', b'TJ'):
                    parts = args[0] if op == b'TJ' else [args[0]]
                    raw = ''.join(str(t) for t in parts if isinstance(t,TextStringObject))
                    if (not all(isinstance(t,(TextStringObject,NumberObject,int,float)) for t in parts)
                        or text is not None or point is None or not 5 <= size <= 100 or widths is None
                        or not raw.strip() or not raw.isascii() or not raw.isprintable() or len(raw)>230):
                        raise ValueError(f'Page {p+1}: this pilot needs simple single-line text objects.')
                    text = raw
                    advance = sum(widths.get(ch,widths['default']) for ch in raw)
                    advance -= sum(float(k) for k in parts if not isinstance(k,TextStringObject))
                    extent = (advance*size/1000 + len(raw)*charspace + raw.count(' ')*wordspace)*stretch/100
                    if not 0 < extent <= 3000:
                        raise ValueError(f'Page {p+1}: text width needs manual review.')
            else:
                raise ValueError(f'Page {p+1}: unsupported page content. Tables, scans and figures need another workflow.')
        if active is not None or stroke is not None or not blocks or len(blocks)>MAX_ROWS_PER_PAGE:
            raise ValueError(f'Page {p+1}: no usable text or too many text blocks.')
        # Compare the content mapped above with independent extraction.
        extracted = page.extract_text()
        if Counter(''.join(extracted.split())) != Counter(''.join(''.join(r['text'].split()) for r in blocks)):
            raise ValueError(f'Page {p+1}: mapped text differs from the PDF text layer.')
        for b in blocks:
            b['x'],b['y'],b['right'] = round(b['x'],2),round(b['y'],2),round(b['right'],2)
        try:
            if figure_row is not None:
                if lines:
                    raise ValueError('Mixed grid and raster figure layouts need manual review.')
                ordered=arrange(blocks,figure_row)
            elif lines:
                outside,grid=cells(lines,blocks)
                top=max(t['y'] for t in grid);bottom=min(t['y'] for t in grid)
                above=[r for r in outside if r['y']>top]
                below=[r for r in outside if r['y']<bottom]
                if len(above)+len(below)!=len(outside) or not above:
                    raise ValueError('Only a standalone simple grid with no text beside it is supported.')
                grid[0]['table_strokes']=strokes
                above=propose(above,'single',page.mediabox)
                below=propose(below,'single',page.mediabox) if below else []
                caption=above[-1]['text']
                number=re.match(r'^Table +([0-9]+)[.: ]',caption,re.I)
                if (any(re.search(r'\bcontinued\b',r['text'],re.I) for r in above[-2:] if re.match(r'^Table\b',r['text'],re.I))
                    or (number and number[1] in captions_seen)):
                    raise ValueError('Continued table detected. This preview cannot join table structures across pages.')
                if number:
                    captions_seen.add(number[1])
                    above[-1]['caption_candidate']=True
                    above[-1]['layout_note']='Confirm this as a Caption if it describes the table directly below.'
                ordered=above+grid+below
            else:
                ordered=propose(blocks,layout,page.mediabox)
        except ValueError as error:
            raise ValueError(f'Page {p+1}: {error}') from error
        streams.append((stream,ordered))
    ordered = [r for _,page in streams for r in page]
    sizes=Counter(b['size'] for b in rows if 'size' in b)
    body=sizes.most_common(1)[0][0]
    for i,r in enumerate(ordered):
        if r.get('figure_candidate'):
            r['role']='Review'
            continue
        r['role']='H1' if i==0 and r['size']>=body+5 else ('H2' if r['size']>=body+3 else 'P')
        if 'table_cell' in r:
            r['role']='TD' if r['table_cell'][0]>=r['table_header_depth'] and r['table_row_span']==1 else 'Review'
            if is_formula(r['text']): r['blocked_semantics']=True
        elif is_formula(r['text']) and not r.get('blocked_semantics'):
            r['formula_candidate'] = True
            r['layout_note'] = 'Possible formula. Choose Formula and give a checked spoken description. The printed notation stays unchanged.'
    return reader,streams,ordered

def is_formula(text):
    # Deliberately narrow: standalone, ASCII, one-text-object equation.
    return re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,7}\s*=\s*[\w()+\- /.*^]{1,100}',text.strip()) is not None

def formula_alternate(row,item):
    alt=item.get('alt')
    if (item.get('alt_confirmed') is not True or not isinstance(alt,str)
        or not 1 <= len(alt.strip()) <= 500 or not alt.isprintable()
        or len(re.findall(r"[A-Za-z]+",alt)) < 3
        or not re.search(r"\b(equals?|equal to|is)\b",alt,re.I)
        or alt.strip().casefold() == row['text'].strip().casefold()):
        raise ValueError('Confirm a spoken formula description (up to 500 characters), including what equals what.')
    return alt.strip()

def export(data,layout,items,title):
    reader,_,rows=scan(data,layout)
    ids={r['id']:r for r in rows}
    if not isinstance(items,list) or any(not isinstance(i,dict) or type(i.get('id')) is not int or i.get('role') not in ROLES for i in items):
        raise ValueError('Assign a supported tag to every text block.')
    if Counter(i['id'] for i in items)!=Counter(ids.keys()):
        raise ValueError('Each text block must appear exactly once.')
    selected=[(ids[i['id']],i['role']) for i in items]
    if any(r.get('blocked_semantics') for r,_ in selected):
        raise ValueError('Export blocked: a possible formula, table, or third column needs semantic review.')
    by_table={}
    for pos,(r,role) in enumerate(selected):
        cell=r.get('table_cell')
        if cell is not None:
            depth=r['table_header_depth']
            allowed=('TH',) if cell[0]<depth or r['table_row_span']>1 else (('TD','TH') if cell[1]==0 else ('TD',))
            if role not in allowed:
                raise ValueError('Confirm column headers and any merged row header before exporting.')
            by_table.setdefault(r['page'],[]).append((pos,cell,role,depth))
        elif role in ('TD','TH'):
            raise ValueError('Table tags are only for detected cells in a complete ruled grid.')
        elif role=='Caption' and not r.get('caption_candidate'):
            raise ValueError('Only the identified table caption can be tagged as Caption.')
    for page_num,table in by_table.items():
        if table != sorted(table,key=lambda c:c[1]) or table[-1][0]-table[0][0]+1!=len(table):
            raise ValueError('Keep table cells together in row-by-row order.')
        first_column={role for _,(ri,ci),role,depth in table if ci==0 and ri>=depth}
        if len(first_column)>1:
            raise ValueError('For this simple table, either all body cells in the first column are row headers or none are.')
        caps=[pos for pos,(r,role) in enumerate(selected) if r['page']==page_num and role=='Caption']
        if caps and caps!=[table[0][0]-1]:
            raise ValueError('Keep the table caption immediately before its grid.')
    alternate={}
    for pos,(r,i) in enumerate(zip((r for r,_ in selected),items)):
        role=i['role']
        if r.get('formula_candidate') and role!='Formula':
            raise ValueError('Export blocked: the possible formula needs a reviewed Formula tag and description.')
        if role=='Formula':
            if not r.get('formula_candidate'):
                raise ValueError('Formula tags require a supported standalone equation.')
            alternate[r['id']]=formula_alternate(r,i)
        if r.get('figure_candidate'):
            if role!='Figure':
                raise ValueError('Confirm the raster Figure and its description before exporting.')
            if pos+1>=len(selected) or selected[pos+1][0]['id']!=r['figure_caption_id'] or selected[pos+1][1]!='P':
                raise ValueError('Keep the separate visible caption as a paragraph immediately after its Figure.')
            alt=i.get('alt')
            if (i.get('alt_confirmed') is not True or not isinstance(alt,str) or not alt.isprintable()
                or not 1 <= len(alt.strip()) <= 1000 or len(re.findall(r"[^\W\d_]+",alt)) < 3
                or alt.strip().casefold() in (r['caption_text'].strip().casefold(),r['text'].strip().casefold())):
                raise ValueError('Enter and confirm a figure description that describes the important content, not just the caption.')
            alternate[r['id']]=alt.strip()
        elif role=='Figure':
            raise ValueError('A Figure tag is allowed only for the identified raster image draw.')
    if any(role == 'Artifact'  and r.get('suggested_role') != 'Artifact' for r,role in selected):
        raise ValueError('Only a reviewed, isolated bottom page number can be marked decorative.')
    if [r['page'] for r,_ in selected]!=sorted(r['page'] for r,_ in selected):
        raise ValueError('Keep blocks on their original pages.')
    last=0
    for _,role in selected:
        if role in ('H1','H2','H3'):
            level=int(role[1])
            if level>last+1:
                raise ValueError('A heading level is missing. Start with H1, then use H2 before H3.')
            last=level
    if not isinstance(title,str) or not title.strip() or len(title)>150:
        raise ValueError('Enter a document title (1–150 characters).')
    writer=PdfWriter(clone_from=reader)
    writer.pdf_header='%PDF-1.7'
    root=writer.root_object
    add=writer._add_object
    tree=obj(Type=name('StructTreeRoot'))
    tref=add(tree)
    doc=obj(Type=name('StructElem'),S=name('Document'),P=tref,K=ArrayObject())
    dref=add(doc)
    tree[name('K')]=dref
    pairs=ArrayObject()
    id_pairs=[]
    by_page={}
    for row,role in selected:
        by_page.setdefault(row['page'],[]).append((row,role))
    for pi,page in enumerate(writer.pages):
        content=page.get_contents()
        by_start={}; by_end=set()
        slots=ArrayObject()
        table_ref=tr_ref=None
        header_ids={}
        row_header_ids={}
        current_row=None
        for r,role in by_page.get(pi+1,()):
            if role=='Artifact':
                by_start[r['start']]=(name(role),None)
                by_end.add(r['end'])
                continue
            n=len(slots)
            parent,parent_ref=doc,dref
            if ('table_cell' in r or role=='Caption') and table_ref is None:
                tab=obj(Type=name('StructElem'),S=name('Table'),P=dref,K=ArrayObject())
                table_ref=add(tab);doc['/K'].append(table_ref)
            if role=='Caption':
                parent,parent_ref=tab,table_ref
            if 'table_cell' in r:
                ri,ci=r['table_cell']
                for start,end in r.get('table_strokes',()):
                    by_start[start]=(name('Artifact'),None);by_end.add(end)
                if ri!=current_row:
                    current_row=ri
                    tr=obj(Type=name('StructElem'),S=name('TR'),P=table_ref,K=ArrayObject())
                    tr_ref=add(tr);tab['/K'].append(tr_ref)
                parent,parent_ref=tr,tr_ref
            node=obj(Type=name('StructElem'),S=name(role),P=parent_ref,Pg=page.indirect_reference,K=NumberObject(n))
            if role=='TH':
                key=TextStringObject(f'header-{pi+1:04d}-{ri+1:03d}-{ci+1:03d}')
                depth=r['table_header_depth']
                node[name('ID')]=key
                attr=obj(O=name('Table'),Scope=name('Row' if ri>=depth else 'Column'))
                if ri>=depth:
                    rowspan=r['table_row_span']
                    for row in range(ri,ri+rowspan):
                        row_header_ids[row]=key
                    if rowspan>1:
                        attr[name('RowSpan')]=NumberObject(rowspan)
                else:
                    span=r['table_span']
                    for col in range(ci,ci+span):
                        header_ids.setdefault(col,[]).append(key)
                    if span>1:
                        attr[name('ColSpan')]=NumberObject(span)
                node[name('A')]=attr
            elif role=='TD':
                keys=list(header_ids[ci])
                if ri in row_header_ids: keys.insert(0,row_header_ids[ri])
                node[name('A')]=obj(O=name('Table'),Headers=ArrayObject(keys))

            if role in ('Formula','Figure'):
                node[name('Alt')]=TextStringObject(alternate[r['id']])
            ref=add(node)
            if role=='TH': id_pairs.extend((key,ref))
            parent['/K'].append(ref);slots.append(ref)
            by_start[r['start']]=(name(role),n);by_end.add(r['end'])
        ops=[]
        for j,entry in enumerate(content.operations):
            if j in by_start:
                role,n=by_start[j]
                ops.append(([role],b'BMC') if n is None else ([role,obj(MCID=NumberObject(n))],b'BDC'))
            ops.append(entry)
            if j in by_end:
                ops.append(([],b'EMC'))
        content.operations=ops
        # Files may share a /Contents stream across pages. Do not overwrite
        # that indirect object: each page needs its own independent MCIDs.
        independent=DecodedStreamObject()
        independent.set_data(content.get_data())
        page[name('Contents')]=add(independent)
        page[name('StructParents')]=NumberObject(pi)
        page[name('Tabs')]=name('S')
        pairs.extend((NumberObject(pi),slots))
    if id_pairs:
        tree[name('IDTree')]=add(obj(Names=ArrayObject(id_pairs)))
    tree[name('ParentTree')]=add(obj(Nums=pairs))
    tree[name('ParentTreeNextKey')]=NumberObject(len(writer.pages))
    root[name('StructTreeRoot')]=tref
    root[name('MarkInfo')]=obj(Marked=BooleanObject(True))
    root[name('Lang')]=TextStringObject('en-US')
    prefs=root.get('/ViewerPreferences')
    if prefs is None:
        root[name('ViewerPreferences')]=obj(DisplayDocTitle=BooleanObject(True))
    else:
        prefs.get_object()[name('DisplayDocTitle')]=BooleanObject(True)
    root.pop(name('Metadata'),None)
    writer.metadata=None
    writer.add_metadata({'/Title':title.strip()})
    buf=io.BytesIO()
    writer.write(buf)
    return buf.getvalue()

def serve():
    token=secrets.token_urlsafe(24)
    state={}
    ocr={}
    ocr_lock=threading.Lock()
    class OCRCancelled(Exception):
        pass

    def run_ocr(data, selection, job_id, stopped):
        def progress(done, total, page, added):
            if stopped.is_set():
                raise OCRCancelled()
            with ocr_lock:
                if ocr.get('id') == job_id:
                    ocr.update(done=done,total=total,page=page,added=added)
        try:
            reader = PdfReader(io.BytesIO(data), strict=True)
            if reader.is_encrypted:
                raise ValueError('Encrypted PDFs are not supported.')
            pages = ocr_selection(len(reader.pages), selection)
            del reader
            result, report = searchable_bytes(data, pages=pages, progress=progress)
            with ocr_lock:
                if stopped.is_set():
                    raise OCRCancelled()
                ocr.update(status='ready',result=result,report=report)
        except OCRCancelled:
            with ocr_lock:
                ocr.update(status='cancelled')
        except ValueError as error:
            with ocr_lock:
                ocr.update(status='error',message=str(error)[:320])
        except Exception:
            with ocr_lock:
                ocr.update(status='error',message='Local OCR could not finish. No PDF copy was created. Check that Tesseract and Poppler work, or try a smaller range.')
    def load(data,layout):
        state.clear()
        reader,_,rows=scan(data,layout)
        state.update(data=data,layout=layout,rows=rows,revision=secrets.token_urlsafe(12))
        return {'rows':rows,'revision':state['revision'],'fingerprint':hashlib.sha256(data).hexdigest(),'title':str((reader.metadata or {}).get('/Title') or '')}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def send(self,data,mime,status=200,filename=None):
            self.send_response(status)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'")
            if filename: self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(data)
        def json(self,data,status=200):
            self.send(json.dumps(data,ensure_ascii=False).encode(),'application/json',status)
        def do_GET(self):
            if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}' or self.path!='/'+token:
                self.json({'error':'Not found'},404);return
            self.send((HERE/'pilot.html').read_bytes(),'text/html; charset=utf-8')
        def do_POST(self):
            if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}' or self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}' or not self.path.startswith('/'+token+'/'):
                self.json({'error':'Not found'},404);return
            action=self.path.split('/')[-1]
            try:
                count=int(self.headers.get('Content-Length',0))
                limit=MAX_LONG_BYTES if action in ('auto','single','two','research-audit','ocr-start') else MAX_BYTES
                if not 0 <= count <= limit: raise ValueError(f'This operation accepts up to {limit//(1024*1024)} MB.')
                data=self.rfile.read(count)
                if action=='sample':
                    self.json(load((HERE/'sample.pdf').read_bytes(),'two'))
                elif action in ('auto','single','two'):
                    self.json(load(data,action))
                elif action=='research-audit':
                    self.send(report_html(io.BytesIO(data)),'text/html; charset=utf-8',filename='Research-PDF-Audit.html')
                elif action=='ocr-start':
                    selection = self.headers.get('X-PDF-Tag-Lab-Pages','')
                    if len(selection)>2048 or not re.fullmatch(r"[0-9,\s-]*",selection,flags=re.ASCII):
                        raise ValueError('Use page numbers and ranges, e.g. 1-30, 110, 400-425.')
                    with ocr_lock:
                        if ocr.get('status')=='running':
                            raise ValueError('An OCR run is already active. Wait or cancel it.')
                        job_id=secrets.token_urlsafe(12)
                        stopped=threading.Event()
                        ocr.clear()
                        ocr.update(id=job_id,stopped=stopped,status='running',done=0,total=None,page=None,added=0)
                    threading.Thread(target=run_ocr,args=(data,selection,job_id,stopped),daemon=True).start()
                    self.json({'id':job_id},202)
                elif action in ('ocr-status','ocr-download','ocr-cancel'):
                    request=json.loads(data)
                    with ocr_lock:
                        if not ocr or request.get('id') != ocr.get('id'):
                            raise ValueError('Open a PDF and only use the current OCR run.')
                        if action=='ocr-cancel' and ocr.get('status')=='running':
                            ocr['stopped'].set()
                        record={k:v for k,v in ocr.items() if k not in ('stopped','result')}
                        result=ocr.get('result')
                    if action=='ocr-download':
                        if record['status']!='ready' or result is None:
                            raise ValueError('No searchable copy is available.')
                        self.send(result,'application/pdf',filename='Searchable-OCR-copy.pdf')
                    else:
                        self.json(record)
                elif action in ('ocr-sample','ocr-copy'):
                    if action == 'ocr-sample':
                        data = (HERE/'fixtures'/'Mixed-Page-OCR-Test.pdf').read_bytes()
                    reader = PdfReader(io.BytesIO(data), strict=True)
                    if reader.is_encrypted or not 1 <= len(reader.pages) <= 8:
                        raise ValueError('Choose an unencrypted PDF of one to eight pages.')
                    result, report = searchable_bytes(data)
                    if result is None:
                        reason = next(iter(report['skipped'].values()), 'no newly recognized text')
                        raise ValueError(f'No searchable copy was created: {reason}.')
                    self.send_response(200)
                    self.send_header('Content-Type','application/pdf')
                    self.send_header('Content-Length',str(len(result)))
                    self.send_header('Cache-Control','no-store')
                    self.send_header('X-Content-Type-Options','nosniff')
                    self.send_header('Content-Disposition','attachment; filename="Searchable-OCR-copy.pdf"')
                    self.send_header('X-PDF-Tag-Lab-OCR',','.join(map(str,report['ocr_pages'])))
                    self.send_header('X-PDF-Tag-Lab-Mixed',','.join(map(str,report['mixed_pages'])))
                    self.end_headers()
                    self.wfile.write(result)
                elif action=='ai':
                    request=json.loads(data)
                    model=request['model']
                    if request.get('revision')!=state.get('revision'): raise ValueError('This review has changed. Open the PDF again.')
                    if not isinstance(model,str) or not state: raise ValueError('Open a sample or PDF first.')
                    page=request.get("page")
                    candidates=[r for r in state["rows"] if r["page"]==page] if type(page) is int else state["rows"]
                    if not candidates or len(candidates)>MAX_ROWS_PER_PAGE: raise ValueError("Choose one page for model suggestions.")
                    lines=[{"text":r["text"],"font_points":r["size"],"page":r["page"]} for r in candidates]
                    roles=[]
                    for start in range(0,len(lines),12):
                        roles.extend(ollama(model,lines[start:start+12],strict_batch=True))
                    self.json({'roles':[{ 'id': r['id'], 'role': a['suggested_tag']} for r,a in zip(candidates,roles)]})
                elif action=='export':
                    body=json.loads(data)
                    if not state: raise ValueError('Open a sample or PDF first.')
                    if body.get('revision')!=state.get('revision'): raise ValueError('This review has changed. Open the PDF again.')
                    out=export(state['data'],state['layout'],body['items'],body['title'])
                    self.send(out,'application/pdf',filename='Tagged-review-copy.pdf')
                else: self.json({'error':'Not found'},404)
            except (ValueError, KeyError, TypeError) as e:
                self.json({'error':str(e)[:320]},400)
            except Exception:
                self.json({'error': 'Could not complete this step. Check that the input matches the pilot limits. For AI, check that local Ollama is running and the named model is installed.'},400)
    with HTTPServer(('127.0.0.1',0),Handler) as server:
        url=f'http://127.0.0.1:{server.server_port}/{token}'
        print(f'PDF Tag Lab Pilot: {url}',flush=True)
        if '--no-browser' not in sys.argv:
            webbrowser.open(url)
        try: server.serve_forever()
        except KeyboardInterrupt: pass

if __name__=='__main__': serve()
