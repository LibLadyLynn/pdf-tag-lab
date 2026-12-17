"""Narrow find/bind for one isolated, captioned image draw."""
import math
import re


def locate(page, resources, ops):
    """Return the target Do operation and placement, without decoding the image."""
    xobjects=resources['/XObject'].get_object()
    if len(xobjects)!=1:
        raise ValueError('Raster Figure review supports exactly one image object per page.')
    key, = xobjects
    image=xobjects[key]
    if (image.get('/Subtype')!='/Image' or image.get('/ColorSpace') not in ('/DeviceRGB','/DeviceGray')
        or image.get('/BitsPerComponent')!=8
        or any(k in image for k in ('/Mask','/SMask','/ImageMask','/OC','/Alternates','/OPI','/StructParent','/Metadata'))):
        raise ValueError('Only a simple RGB or grayscale raster image is supported, not forms or masked images.')
    if not 32 <= image.get('/Width',0) <= 4096 or not 32 <= image.get('/Height',0) <= 4096:
        raise ValueError('Raster figure dimensions must be 32 to 4,096 pixels per side.')
    filters=image.get('/Filter',[])
    if isinstance(filters,str): filters=[filters]
    if not isinstance(filters,list) or any(f not in ('/ASCII85Decode','/FlateDecode','/DCTDecode') for f in filters):
        raise ValueError('This image encoding needs manual review.')
    draws=[i for i,(_,op) in enumerate(ops) if op in (b'Do',b'INLINE IMAGE')]
    if len(draws)!=1:
        raise ValueError('Raster Figure review supports exactly one image draw per page.')
    i,=draws
    if (i<2 or i+1>=len(ops) or ops[i]!=([key],b'Do')
        or ops[i-2]!=([],b'q') or ops[i+1]!=([],b'Q')
        or ops[i-1][1]!=b'cm' or len(ops[i-1][0])!=6
        or [j for j,(_,op) in enumerate(ops) if op in (b'q',b'Q')]!=[i-2,i+1]):
        raise ValueError('Raster figure draw must be isolated in a simple graphics state.')
    w,b,c,h,x,y=map(float,ops[i-1][0])
    l, bot, r, t=map(float,page.cropbox)
    if (not all(math.isfinite(n) for n in (w,b,c,h,x,y)) or b or c
        or w<48 or h<48 or not l<=x<x+w<=r or not bot<=y<y+h<=t
        or w*h>(r-l)*(t-bot)*.65):
        raise ValueError('Rotated, skewed, clipped or page-filling images (including scans) are unsupported.')
    return i,(x,y,w,h)


def arrange(blocks, image):
    x,y,w,h=image.pop('box')
    top=y+h
    # No side-by-side text or selectable overlay: this is one block in reading order.
    above=[r for r in blocks if r['y']-r['size']*.3>=top+1]
    below=[r for r in blocks if r['y']+r['size']<=y-1]
    if not above or not below or len(above)+len(below)!=len(blocks):
        raise ValueError('The raster figure must be isolated between live text and a separate caption, not a scan or a text overlay.')
    sort=lambda r:(-r['y'],r['x'])
    above.sort(key=sort);below.sort(key=sort)
    caption=below[0]
    if (not re.match(r'^(?:Figure|Fig\.)\s+\d+[.: ]',caption['text'],re.I)
        or not 3<=y-caption['y']<=60 or caption['right']<x or caption['x']>x+w):
        raise ValueError('A separate, nearby selectable Figure-number caption below the image is required.')
    caption['layout_note']='Visible figure caption. Kept as a separate paragraph to avoid hiding it behind image alt text.'
    image['figure_caption_id']=caption['id']
    image['caption_text']=caption['text']
    return above+[image]+below
