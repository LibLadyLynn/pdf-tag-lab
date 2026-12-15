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

ROLES = ('H1', 'H2', 'H3', 'P')
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS_PER_PAGE = 160
MAX_LONG_BYTES = 80 * 1024 * 1024
HERE = Path(__file__).resolve().parent
OUTSIDE = {b'cm', b'q', b'Q'}
INSIDE = {b'Tf',b'TL',b'Tm',b'Td',b'TD',b'T*',b'Tc',b'Tw',b'Tz',b'Ts',b'Tj',b'TJ'}

def scan(data, layout):
    if layout not in ('single','two'):
        raise ValueError('Choose a one- or two-column layout.')
    reader = PdfReader(io.BytesIO(data), strict=True)
    if reader.is_encrypted:
        raise ValueError('Encrypted PDFs are not supported.')
    root = reader.trailer['/Root']
    if any(k in root for k in ('/StructTreeRoot','/MarkInfo','/AcroForm','/Perms','/OpenAction','/AA','/Names','/Collection','/OCProperties','/Outlines')):
        raise ValueError('This pilot does not retag existing tags, forms, signed or interactive PDFs, bookmarks, or layers.')
    if not 1 <= len(reader.pages) <= MAX_PAGES:
        raise ValueError(f'Text-tag review accepts 1 to {MAX_PAGES} compatible pages.')
    rows, streams = [], []
    for p, page in enumerate(reader.pages):
        if page.rotation or any(k in page for k in ('/Annots','/AA','/StructParents','/Group')) or bool(page.get('/Trans', {})):
            raise ValueError(f'Page {p+1}: linked, rotated or interactive content needs manual review.')
        resources = page.get('/Resources', {}).get_object()
        if any(k in resources for k in ('/XObject','/ExtGState','/Pattern','/Properties','/Shading')):
            raise ValueError(f'Page {p+1}: images, graphics or advanced effects need manual review.')
        stream = page.get_contents()
        if stream is None or len(stream.get_data()) > 1_000_000:
            raise ValueError(f'Page {p+1}: no supported text stream.')
        active, size, text, point, blocks = None, 0, None, None, []
        for i, (args, op) in enumerate(stream.operations):
            if op == b'BT' and active is None:
                active, text, point = i, None, None
            elif op == b'ET' and active is not None:
                if text is not None:
                    blocks.append({'id':len(rows)+1,'page':p+1,'start':active,'end':i,
                                  'x':point[0], 'y':point[1], 'size':size,'text':text})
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
                        or text is not None or point is None or not 5 <= size <= 100
                        or not raw.strip() or not raw.isascii() or not raw.isprintable() or len(raw)>230):
                        raise ValueError(f'Page {p+1}: this pilot needs simple single-line text objects.')
                    text = raw
            else:
                raise ValueError(f'Page {p+1}: unsupported page content. Tables, scans and figures need another workflow.')
        if active is not None or not blocks or len(blocks)>MAX_ROWS_PER_PAGE:
            raise ValueError(f'Page {p+1}: no usable text or too many text blocks.')
        # Compare the content mapped above with independent extraction.
        extracted = page.extract_text()
        if Counter(''.join(extracted.split())) != Counter(''.join(''.join(r['text'].split()) for r in blocks)):
            raise ValueError(f'Page {p+1}: mapped text differs from the PDF text layer.')
        mid = (float(page.mediabox.right)+float(page.mediabox.left))/2
        for b in blocks:
            b['x'],b['y'] = round(b['x'],2),round(b['y'],2)
        sort = lambda b: (-b['y'], b['x'])
        if layout == 'two':
            biggest=max(b['size'] for b in blocks)
            left=[b for b in blocks if b['x']<mid]
            right=[b for b in blocks if b['x']>=mid]
            if not left or not right:
                raise ValueError(f'Page {p+1}: could not find both columns.')
            pre=[b for b in left if b['y']>max(x['y'] for x in right)+8 and b['size']==biggest]
            ordered=sorted(pre,key=sort)+sorted([b for b in left if b not in pre],key=sort)+sorted(right,key=sort)
        else:
            ordered=sorted(blocks,key=sort)
        streams.append((stream,ordered))
    ordered = [r for _,page in streams for r in page]
    sizes=Counter(b['size'] for b in rows)
    body=sizes.most_common(1)[0][0]
    for i,r in enumerate(ordered):
        r['role']='H1' if i==0 and r['size']>=body+5 else ('H2' if r['size']>=body+3 else 'P')
    return reader,streams,ordered

def export(data,layout,items,title):
    reader,_,rows=scan(data,layout)
    ids={r['id']:r for r in rows}
    if not isinstance(items,list) or any(not isinstance(i,dict) or type(i.get('id')) is not int or i.get('role') not in ROLES for i in items):
        raise ValueError('Assign a supported tag to every text block.')
    if Counter(i['id'] for i in items)!=Counter(ids.keys()):
        raise ValueError('Each text block must appear exactly once.')
    selected=[(ids[i['id']],i['role']) for i in items]
    if [r['page'] for r,_ in selected]!=sorted(r['page'] for r,_ in selected):
        raise ValueError('Keep blocks on their original pages.')
    last=0
    for _,role in selected:
        if role!='P':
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
    by_page={}
    for row,role in selected:
        by_page.setdefault(row['page'],[]).append((row,role))
    for pi,page in enumerate(writer.pages):
        content=page.get_contents()
        by_start={}; by_end=set()
        slots=ArrayObject()
        for n,(r,role) in enumerate(by_page.get(pi+1,())):
            node=obj(Type=name('StructElem'),S=name(role),P=dref,Pg=page.indirect_reference,K=NumberObject(n))
            ref=add(node)
            doc['/K'].append(ref);slots.append(ref)
            by_start[r['start']]=(name(role),n);by_end.add(r['end'])
        ops=[]
        for j,entry in enumerate(content.operations):
            if j in by_start:
                role,n=by_start[j];ops.append(([role,obj(MCID=NumberObject(n))],b'BDC'))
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
                limit=MAX_LONG_BYTES if action in ('single','two','research-audit','ocr-start') else MAX_BYTES
                if not 0 <= count <= limit: raise ValueError(f'This operation accepts up to {limit//(1024*1024)} MB.')
                data=self.rfile.read(count)
                if action=='sample':
                    self.json(load((HERE/'sample.pdf').read_bytes(),'two'))
                elif action in ('single','two'):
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
