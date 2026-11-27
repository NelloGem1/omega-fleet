#!/usr/bin/env python3
"""GEO ENGINE — fundamental visual primitives as structured descriptions.
Every visual object is data: type, geometry params, transform, style.
Rendered to PIL via geo_draw(). Deterministic, no external deps."""
import math
from PIL import Image, ImageDraw

def hx(c, default=(200,200,200)):
    if isinstance(c,(tuple,list)): return tuple(int(v) for v in c[:3])
    c=(c or '#c8c8c8').lstrip('#')
    try: return tuple(int(c[i:i+2],16) for i in (0,2,4))
    except Exception: return default

def T(x=0,y=0,s=1.0,r=0.0):
    """Transform: translate, uniform scale, rotate(deg) about origin."""
    return {'tx':x,'ty':y,'s':s,'r':r}

def xf(pt,t):
    """apply transform to point (rotate->scale->translate)"""
    x,y=pt; a=math.radians(t.get('r',0)); c,s_=math.cos(a),math.sin(a)
    x,y=x*c-y*s_, x*s_+y*c
    return (x*t.get('s',1)+t.get('tx',0), y*t.get('s',1)+t.get('ty',0))

def bezier(p0,p1,p2,p3,n=24,**kw):
    """cubic bezier -> polyline points (Module A: curves)."""
    pts=[]
    for i in range(n+1):
        t=i/n; u=1-t
        x=u**3*p0[0]+3*u*u*t*p1[0]+3*u*t*t*p2[0]+t**3*p3[0]
        y=u**3*p0[1]+3*u*u*t*p1[1]+3*u*t*t*p2[1]+t**3*p3[1]
        pts.append((x,y))
    return {'type':'poly','pts':pts,'t':T(),'close':False,**kw}

def poly(pts,t=None,**kw): return {'type':'poly','pts':pts,'t':t or T(),**kw}
def circle(x,y,r,**kw): return {'type':'circle','x':x,'y':y,'r':r,'t':T(),**kw}
def ellipse(x,y,rx,ry,**kw): return {'type':'ellipse','x':x,'y':y,'rx':rx,'ry':ry,'t':T(),**kw}
def line(x1,y1,x2,y2,**kw): return {'type':'line','pts':[(x1,y1),(x2,y2)],'t':T(),**kw}
def rect(x,y,w,h,**kw): return {'type':'rect','x':x,'y':y,'w':w,'h':h,'t':T(),**kw}
def arc(x,y,r,a0,a1,**kw): return {'type':'arc','x':x,'y':y,'r':r,'a0':a0,'a1':a1,'t':T(),**kw}

def _fill(kw): return hx(kw.get('fill')) if kw.get('fill') else None
def _outline(kw): return hx(kw.get('outline')) if kw.get('outline') else None

def draw_shape(d, s):
    """draw one shape dict onto ImageDraw d (already in target coords)."""
    t=s.get('t') or T(); ty=s['type']; kw={k:v for k,v in s.items() if k not in('type','pts','x','y','w','h','r','rx','ry','a0','a1','t')}
    if ty=='poly' or ty=='line':
        pts=[xf(p,t) for p in s['pts']]
        f=_fill(kw); o=_outline(kw)
        close = s.get('close', ty=='poly')
        if ty=='poly' and f and close: d.polygon(pts,fill=f)
        elif ty=='poly' and f and not close: d.line(pts,fill=f,width=int(kw.get('width',1)),joint='curve')
        if o: d.line(pts+[pts[0]] if close else pts,fill=o,width=int(kw.get('width',1)),joint='curve')
        elif ty=='poly' and not f and not o and close: d.polygon(pts,fill=(60,60,60))
    elif ty=='rect':
        x,y=xf((s['x'],s['y']),t); w=s['w']*t.get('s',1); h=s['h']*t.get('s',1)
        box=[x,y,x+w,y+h]; f=_fill(kw); o=_outline(kw)
        if f: d.rectangle(box,fill=f)
        if o: d.rectangle(box,outline=o,width=int(kw.get('width',1)))
    elif ty=='circle' or ty=='ellipse':
        x,y=xf((s['x'],s['y']),t); rx=(s.get('rx',s.get('r')))*t.get('s',1); ry=(s.get('ry',s.get('r')))*t.get('s',1)
        box=[x-rx,y-ry,x+rx,y+ry]; f=_fill(kw); o=_outline(kw)
        if f: d.ellipse(box,fill=f)
        if o: d.ellipse(box,outline=o,width=int(kw.get('width',1)))
    elif ty=='arc':
        x,y=xf((s['x'],s['y']),t); r=s['r']*t.get('s',1)
        a0=math.radians(s['a0']-t.get('r',0)); a1=math.radians(s['a1']-t.get('r',0))
        d.arc([x-r,y-r,x+r,y+r],math.degrees(a0),math.degrees(a1),fill=_outline(kw) or (255,255,255),width=int(kw.get('width',2)))

def render_shapes(shapes,W,H,bg=None):
    """shapes: list of geo dicts -> PIL Image RGB."""
    im=Image.new('RGB',(W,H),hx(bg,(12,14,22))) if bg else Image.new('RGB',(W,H))
    d=ImageDraw.Draw(im,'RGBA')
    for s in shapes: draw_shape(d,s)
    return im
