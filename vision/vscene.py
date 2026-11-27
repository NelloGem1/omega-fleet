#!/usr/bin/env python3
"""SCENE COMPOSER — multi-depth scene construction.
Layers: sky/background -> middle ground -> foreground objects.
Supports: depth scaling, drop shadows, lighting (radial + ambient),
camera transforms (pan/zoom), palettes. Deterministic per seed."""
import math, random
from PIL import Image, ImageDraw, ImageFilter
import geo, objects

def _vgrad(W,H,c_top,c_bot):
    im=Image.new('RGB',(W,H))
    d=ImageDraw.Draw(im)
    ct,cb=geo.hx(c_top),geo.hx(c_bot)
    for y in range(H):
        t=y/max(1,H-1); c=tuple(int(ct[i]+(cb[i]-ct[i])*t) for i in range(3))
        d.line([(0,y),(W,y)],fill=c)
    return im

def _lighting(im,lights=None,ambient=0.0):
    """lights: [(x,y,radius,color,intensity)] radial glows; ambient dims."""
    W,H=im.size
    lay=Image.new('RGBA',(W,H),(0,0,0,int(ambient*255)))
    d=ImageDraw.Draw(lay)
    for x,y,r,col,inten in (lights or []):
        c=geo.hx(col)
        for rr in range(int(r),0,-6):
            a=int(60*inten*(1-rr/r))
            d.ellipse([x-rr,y-rr,x+rr,y+rr],fill=c+(a,))
    lay=lay.filter(ImageFilter.GaussianBlur(r*0.15 if lights else 1))
    return Image.alpha_composite(im.convert('RGBA'),lay).convert('RGB')

def _shadow(obj_im,dx=6,dy=8,alpha=90):
    a=obj_im.split()[3] if obj_im.mode=='RGBA' else None
    sh=Image.new('RGBA',obj_im.size,(0,0,0,0))
    alpha_ch=Image.new('L',obj_im.size,alpha)
    sh.paste(Image.new('RGBA',obj_im.size,(10,10,20,255)),(0,0),obj_im.split()[3])
    # simpler: silhouette via alpha
    sil=Image.new('RGBA',obj_im.size,(8,10,18,alpha))
    sil.putalpha(obj_im.split()[3].point(lambda v:int(v*alpha/255)))
    canvas=Image.new('RGBA',obj_im.size,(0,0,0,0))
    canvas.paste(sil,(dx,dy),sil.split()[3])
    return canvas

def render_obj_layer(obj,scale=1.0,ground_y=None,W=960,H=540):
    """render one constructed object onto transparent layer at given scale,
    anchored so its bbox bottom sits at ground_y (default lower third)."""
    # render tight
    b=obj['bbox']; bw=max(1,b[2]-b[0]); bh=max(1,b[3]-b[1])
    pad=8
    tight=Image.new('RGBA',(int(bw)+2*pad,int(bh)+2*pad),(0,0,0,0))
    d=ImageDraw.Draw(tight)
    for s in obj['shapes']:
        s2=dict(s); t=dict(s.get('t') or {}); t['tx']=t.get('tx',0)-b[0]+pad; t['ty']=t.get('ty',0)-b[1]+pad
        s2['t']=t; geo.draw_shape(d,s2)
    if scale!=1.0: tight=tight.resize((max(1,int(tight.width*scale)),max(1,int(tight.height*scale))),Image.LANCZOS)
    layer=Image.new('RGBA',(W,H),(0,0,0,0))
    gy = ground_y if ground_y is not None else H*0.78
    x=int(W*0.5-tight.width/2); y=int(gy-tight.height)
    layer.alpha_composite(tight,(x,y))
    return layer,tight

PALETTE_TO_SKY={'noir':('#0a0f24','#1a2440'),'dawn':('#2a1a3a','#c46a4a'),
 'steel':('#0d1420','#2a3a55'),'forest':('#0a1a12','#1e3a28'),
 'ember':('#1a0d0d','#4a2418'),'violet':('#14101f','#3a2a55')}

def cinema_to_vscene(cscene, W=960, H=540):
    """Bridge: cinema screenplay scene dict -> vscene spec.
    Maps palette/env/camera/figures to layered construction.
    figures:[{x,y,s,col,pose}] become 'human' objects at their positions."""
    pal=cscene.get('palette','noir'); sky=PALETTE_TO_SKY.get(pal,PALETTE_TO_SKY['noir'])
    env=cscene.get('env','city')
    objs=[]
    # environment dressing by env type
    if env in('city','dawn','steel','violet'):
        for i,fx in enumerate((0.12,0.3,0.5,0.68,0.85)):
            objs.append({'kind':'building','x':fx,'s':0.9+0.3*((i*37)%3)/2,
                         'floors':4+(i*13)%5,'depth':0 if i%2 else 1})
    elif env=='forest':
        for i,fx in enumerate((0.1,0.3,0.55,0.8)):
            objs.append({'kind':'tree','x':fx,'s':1.0+0.3*(i%2),'depth':i%2})
    elif env=='ember':
        objs.append({'kind':'gear','x':0.5,'s':1.4,'depth':1})
    # figures -> humans (x is pixels in cinema coords; normalize to 0..1)
    for f in cscene.get('figures',[]):
        objs.append({'kind':'human','x':f.get('x',W/2)/W,'s':f.get('s',100)/80,
                     'col':f.get('col','#e8e8ff'),'pose':f.get('pose','stand'),
                     'depth':2})
    cam={'pan':0,'zoom':1.0}
    if cscene.get('camera')=='push-in': cam['zoom']=1.15
    elif cscene.get('camera')=='pull-back': cam['zoom']=0.9
    return {'sky':list(sky),'ground':'#101828','ground_y':H*0.72,
            'ambient':0.18,'lights':[(W*0.5,H*0.3,200,'#ffd890',0.4)],
            'objects':objs,'shadows':True,'camera':cam}

def compose(scene,W=960,H=540,seed=0,t=0.0):
    """scene dict: {sky:[top,bottom], lights, ambient, ground_y,
       objects:[{kind,x,y,s,depth,z,**kw}], shadows:bool, camera:{pan,zoom}}
    depth: 0=bg(small,high) 1=mg 2=fg(large,low). Returns PIL RGB."""
    rnd=random.Random(seed)
    im=_vgrad(W,H,*scene.get('sky',['#0a0f24','#1a2440']))
    # ground strip
    gy=scene.get('ground_y',H*0.72)
    d=ImageDraw.Draw(im)
    d.rectangle([0,int(gy),W,H],fill=geo.hx(scene.get('ground','#101828')))
    # perspective ground grid converging to vanishing point (Module A)
    if scene.get('perspective'):
        vx,vy=W*0.5,gy
        gc=geo.hx(scene.get('grid_color','#2a3a55'))
        for i in range(-8,9):
            xb=W/2+i*W*0.09
            d.line([(xb,H),(vx,vy)],fill=gc,width=1)
        for k in range(1,7):
            t=k/7; y=gy+(H-gy)*t*t
            d.line([(0,y),(W,y)],fill=gc,width=1)
    im=im.convert('RGBA')
    # objects sorted by depth
    objs=sorted(scene.get('objects',[]),key=lambda o:o.get('depth',1))
    placed=[]
    for o in objs:
        try: obj=objects.construct(o['kind'],**{k:v for k,v in o.items() if k in objects.OBJECTS[o['kind']].__code__.co_varnames})
        except Exception:
            obj=objects.construct(o['kind'])
        depth=o.get('depth',1); sc=o.get('s',1.0)*(0.6+0.4*depth)
        layer,tight=render_obj_layer(obj,scale=sc,ground_y=gy+ (2-depth)*6,W=W,H=H)
        # x offset: spec x is 0..1 across width
        xoff=int((o.get('x',0.5)-0.5)*W*0.8)
        layer=layer.transform(layer.size,Image.AFFINE,(1,0,xoff,0,1,0),resample=Image.BICUBIC)
        if scene.get('shadows',True):
            sh=_shadow(layer,dx=5,dy=7)
            sh=sh.transform(sh.size,Image.AFFINE,(1,0,xoff,0,1,0),resample=Image.BICUBIC)
            im=Image.alpha_composite(im,sh)
        im=Image.alpha_composite(im,layer)
        placed.append({'kind':o['kind'],'x':o.get('x',0.5),'depth':depth})
    # camera: pan (px) + zoom
    cam=scene.get('camera',{})
    pan=cam.get('pan',0); zoom=cam.get('zoom',1.0)
    if zoom!=1.0 or pan:
        nw,nh=int(W/zoom),int(H/zoom)
        im2=im.resize((nw,nh),Image.LANCZOS)
        px=int((W-nw)/2+pan); py=int((H-nh)/2)
        canvas=Image.new('RGBA',(W,H),(0,0,0,255)); canvas.paste(im2,(px,py))
        im=canvas
    im=_lighting(im.convert('RGB'),scene.get('lights'),scene.get('ambient',0.15))
    return im.convert('RGB'),placed
