#!/usr/bin/env python3
"""OBJECT LIBRARY — composite visual objects built from geo primitives.
Each constructor returns {'shapes':[geo...], 'components':[names], 'bbox':(x0,y0,x1,y1), 'spec':{...}}
Coordinates are local (origin at object anchor); caller places via geo.T transform."""
from geo import *

def _bbox(shapes):
    xs=[];ys=[]
    for s in shapes:
        if s['type'] in('circle','ellipse'): xs+=[s['x']-s.get('rx',s.get('r',0)),s['x']+s.get('rx',s.get('r',0))]; ys+=[s['y']-s.get('ry',s.get('r',0)),s['y']+s.get('ry',s.get('r',0))]
        elif s['type']=='rect': xs+=[s['x'],s['x']+s['w']]; ys+=[s['y'],s['y']+s['h']]
        elif 'pts' in s: xs+=[p[0] for p in s['pts']]; ys+=[p[1] for p in s['pts']]
    return (min(xs),min(ys),max(xs),max(ys)) if xs else (0,0,0,0)

def _obj(name,shapes,spec):
    return {'name':name,'shapes':shapes,'components':spec.get('components',[]),
            'bbox':_bbox(shapes),'spec':spec}

# ---------- nature ----------
def tree(x=0,y=0,s=1.0,crown='#2e7d46',trunk='#5d4037'):
    sh=[rect(x-4*s,y-30*s,8*s,30*s,fill=trunk)]
    for dx,dy,r in [(-14,-38,16),(14,-40,15),(0,-52,18)]:
        sh.append(circle(x+dx*s,y+dy*s,r*s,fill=crown))
    return _obj('tree',sh,{'components':['trunk','3x canopy circles'],'params':{'s':s}})

def bird(x=0,y=0,s=1.0,body='#e8e8ff',wing='#7aa2ff',pose='perch'):
    sh=[ellipse(x,y,14*s,9*s,fill=body),circle(x+12*s,y-4*s,5*s,fill=body)]
    if pose=='fly':
        sh+=[poly([(x-4*s,y-8*s),(x-24*s,y-20*s),(x-14*s,y-4*s)],fill=wing),
             poly([(x-4*s,y-8*s),(x-24*s,y+4*s),(x-14*s,y-4*s)],fill=wing)]
    else:
        sh.append(poly([(x-2*s,y-8*s),(x-16*s,y-16*s),(x-8*s,y-4*s)],fill=wing))
    sh.append(poly([(x+16*s,y-5*s),(x+22*s,y-3*s),(x+16*s,y-1*s)],fill='#f4a261'))  # beak
    sh.append(circle(x+13*s,y-5*s,1.4*s,fill='#111'))                            # eye
    return _obj('bird',sh,{'components':['body','head','wing','beak','eye'],'params':{'pose':pose,'s':s}})

# ---------- built environment ----------
def building(x=0,y=0,s=1.0,walls='#3a4a6b',glass='#7fb3d5',floors=5):
    bw,bh=26*s,14*s*floors
    sh=[rect(x,y-bh,bw,bh,fill=walls)]
    for f in range(1,floors):
        sh.append(line(x+2*s,y-bh+f*bh/floors,x+bw-2*s,y-bh+f*bh/floors,outline='#22304d',width=1))
    for fx in range(2):
        for fy in range(floors):
            wx=x+4*s+fx*10*s; wy=y-bh+3*s+fy*bh/floors
            sh.append(rect(wx,wy,5*s,4*s,fill=glass))
    return _obj('building',sh,{'components':[f'{floors} floors','windows','frame'],'params':{'floors':floors,'s':s}})

def vehicle(x=0,y=0,s=1.0,body='#c0392b'):
    sh=[poly([(x-20*s,y),(x+20*s,y),(x+14*s,y-12*s),(x-14*s,y-12*s)],fill=body),
        poly([(x-8*s,y-12*s),(x+8*s,y-12*s),(x+5*s,y-20*s),(x-5*s,y-20*s)],fill='#bfe3ff'),
        circle(x-10*s,y-2*s,4*s,fill='#222'),circle(x+10*s,y-2*s,4*s,fill='#222')]
    return _obj('vehicle',sh,{'components':['body','cabin','2 wheels'],'params':{'s':s}})

# ---------- furniture / interior ----------
def chair(x=0,y=0,s=1.0,wood='#8a5a2b'):
    sh=[rect(x-10*s,y-20*s,20*s,4*s,fill=wood),rect(x-10*s,y-4*s,20*s,4*s,fill=wood),
        rect(x-8*s,y-16*s,3*s,16*s,fill=wood),rect(x+5*s,y-16*s,3*s,16*s,fill=wood),
        rect(x-8*s,y-34*s,3*s,14*s,fill=wood),rect(x+5*s,y-34*s,3*s,14*s,fill=wood),
        rect(x-8*s,y-34*s,16*s,3*s,fill=wood)]
    return _obj('chair',sh,{'components':['seat','back','4 legs'],'params':{'s':s}})

# ---------- figures ----------
def human(x=0,y=0,s=1.0,col='#e8e8ff',pose='stand'):
    """primitive humanoid: head circle + torso + limbs as thick lines."""
    sh=[circle(x,y-46*s,7*s,fill=col),rect(x-6*s,y-38*s,12*s,22*s,fill=col)]
    if pose=='walk':
        sh+=[line(x-3*s,y-16*s,x-12*s,y+2*s,outline=col,width=int(4*s)),
             line(x+3*s,y-16*s,x+12*s,y+2*s,outline=col,width=int(4*s)),
             line(x-3*s,y-16*s,x-14*s,y-2*s,outline=col,width=int(4*s)),
             line(x+3*s,y-16*s,x+13*s,y-6*s,outline=col,width=int(4*s))]
    else:
        sh+=[line(x-5*s,y-34*s,x-14*s,y-14*s,outline=col,width=int(4*s)),
             line(x+5*s,y-34*s,x+14*s,y-14*s,outline=col,width=int(4*s)),
             line(x-3*s,y-16*s,x-4*s,y+2*s,outline=col,width=int(4*s)),
             line(x+3*s,y-16*s,x+4*s,y+2*s,outline=col,width=int(4*s))]
    return _obj('human',sh,{'components':['head','torso','2 arms','2 legs'],'params':{'pose':pose,'s':s}})

def cube_iso(x=0,y=0,s=1.0,col='#4a90d9'):
    """isometric-ish cube from 3 visible faces (polygons)."""
    w,h,d=30*s,30*s,15*s
    top=[(x,y-h/2-d/2),(x+w/2,y-h/2),(x+w/2+d/2,y),(x+d/2,y-h/2-d/2)]
    left=[(x,y-h/2-d/2),(x+d/2,y-h/2-d/2),(x+d/2,y+h/2-d/2),(x,y+h/2-d/2)]
    right=[(x+w/2,y-h/2),(x+w/2+d/2,y),(x+w/2+d/2,y+h/2),(x+w/2,y+h/2)]
    sh=[poly(top,fill=tuple(min(255,int(c*1.25)) for c in hx(col))),
        poly(left,fill=hx(col)),
        poly(right,fill=tuple(int(c*0.6) for c in hx(col)))]
    return _obj('cube_iso',sh,{'components':['top face','left face','right face'],'params':{'s':s}})

def gear(x=0,y=0,s=1.0,col='#b8b8c8',teeth=8):
    sh=[circle(x,y,16*s,fill=col),circle(x,y,6*s,fill='#2a2a33')]
    for i in range(teeth):
        a=2*math.pi*i/teeth
        sh.append(rect(x+math.cos(a)*16*s-3*s,y+math.sin(a)*16*s-3*s,6*s,6*s,fill=col))
    return _obj('gear',sh,{'components':[f'{teeth} teeth','hub','rim'],'params':{'teeth':teeth,'s':s}})

def circle_obj(x=0,y=0,s=1.0,col='#e02424'):
    return _obj('circle',[circle(x,y,20*s,fill=col)],{'components':['disc'],'params':{'s':s,'col':col}})

def square_obj(x=0,y=0,s=1.0,col='#4a90d9'):
    sh=[rect(x-20*s,y-20*s,40*s,40*s,fill=col)]
    return _obj('square',sh,{'components':['face'],'params':{'s':s,'col':col}})

# ---------- registry ----------
OBJECTS={'tree':tree,'bird':bird,'building':building,'vehicle':vehicle,
         'chair':chair,'human':human,'cube_iso':cube_iso,'gear':gear,
         'circle':circle_obj,'square':square_obj}

def construct(kind,x=0,y=0,s=1.0,**kw):
    fn=OBJECTS.get(kind)
    if not fn: raise ValueError(f'unknown object kind: {kind} (have {sorted(OBJECTS)})')
    return fn(x,y,s,**kw)

def place(obj,t):
    """return new obj with all shapes transformed by geo transform t"""
    out=dict(obj); out['shapes']=[dict(s,t=t) for s in obj['shapes']]
    return out

def render_object(obj,W=512,H=512,bg=None):
    """render single object centered-ish on canvas"""
    from PIL import Image
    im=Image.new('RGB',(W,H),hx(bg,(12,14,22)) if bg else (12,14,22))
    from PIL import ImageDraw
    d=ImageDraw.Draw(im,'RGBA')
    for s in obj['shapes']: draw_shape(d,s)
    return im
