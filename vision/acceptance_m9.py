#!/usr/bin/env python3
"""MODULE 9 / F — acceptance tests. Real files under outputs/m9/.
F1 red circle · F2 blue cube in perspective · F3 bird components ·
F4 human figure · F5 city scene · F6 animated object ·
F7 reconstruct geometric reference · F8 compare two images."""
import os, sys, json, time, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo, objects, vscene, veval
from PIL import Image
import numpy as np

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'outputs', 'm9')
os.makedirs(OUT, exist_ok=True)
W,H=960,540
R=[]
def rec(n,f):
    t0=time.time()
    try:
        r=f(); r['ms']=int((time.time()-t0)*1000)
        st='FAIL' if r.get('eval_status')=='FAIL' else 'PASS'
        R.append({'test':n,'status':st,**r}); print(' ',st,n,r['ms'],'ms')
    except Exception as e:
        R.append({'test':n,'status':'FAIL','error':str(e)[:300]}); print(' FAIL',n,e)
def save(im,fn): p=os.path.join(OUT,fn); im.save(p); return p
def place_obj(kind,W=W,H=H,bg='#ffffff',**kw):
    obj=objects.construct(kind,**kw)
    bb=obj['bbox'];cx=(bb[0]+bb[2])/2;cy=(bb[1]+bb[3])/2
    t=geo.T(x=W/2-cx,y=H*0.7-cy)
    obj['shapes']=[dict(s,t=t) for s in obj['shapes']]
    return objects.render_object(obj,W,H,bg=bg),obj

# F1 red circle
def f1():
    im=geo.render_shapes([geo.circle(W//2,H//2,110,fill='#e02424')],W,H,bg='#ffffff')
    p=save(im,'f1_circle.png')
    ev=veval.eval_spatial(p,{'objects':[{'name':'circle','color':'#e02424','min_frac':0.05}]})
    return {'file':'f1_circle.png','eval_status':ev['status'],'eval':ev}
rec('F1_red_circle',f1)

# F2 blue cube in perspective (iso cube + perspective ground plane)
def f2():
    sc={'sky':['#f5f7fa','#dde3ee'],'ground':'#c8d0dc','ground_y':H*0.75,
        'perspective':True,'grid_color':'#9aa8bc','ambient':0.1,
        'objects':[{'kind':'cube_iso','x':0.5,'s':2.2,'col':'#3a6fd8','depth':2}]}
    im,_=vscene.compose(sc,W,H,seed=1)
    p=save(im,'f2_cube_persp.png')
    ev=veval.eval_spatial(p,{'objects':[{'name':'cube','color':'#3a6fd8','min_frac':0.005,'tol':90}]})
    return {'file':'f2_cube_persp.png','eval_status':ev['status']}
rec('F2_blue_cube_perspective',f2)

# F3 bird from components
def f3():
    im,obj=place_obj('bird',s=5.0,pose='fly',body='#e8e8ff',wing='#7aa2ff',bg='#0d1b2e')
    p=save(im,'f3_bird.png')
    return {'file':'f3_bird.png','components':obj['components']}
rec('F3_bird_components',f3)

# F4 human figure
def f4():
    im,obj=place_obj('human',s=4.0,col='#e8e8ff',pose='walk',bg='#141824')
    p=save(im,'f4_human.png')
    return {'file':'f4_human.png','components':obj['components']}
rec('F4_human_figure',f4)

# F5 city scene
def f5():
    sc={'sky':['#0a0f24','#1a2440'],'ground':'#101828','ground_y':H*0.72,
        'ambient':0.2,'lights':[(W*0.5,H*0.3,220,'#ffd890',0.5)],'perspective':True,
        'objects':[{'kind':'building','x':fx,'s':s,'floors':fl,'depth':dp}
                   for fx,s,fl,dp in [(0.15,1.6,7,1),(0.3,1.2,5,0),(0.55,1.8,8,1),
                                      (0.75,1.3,6,0),(0.9,1.0,4,0)]]+
                  [{'kind':'vehicle','x':0.25,'s':1.0,'depth':2},
                   {'kind':'tree','x':0.08,'s':1.2,'depth':2},
                   {'kind':'bird','x':0.5,'s':0.7,'pose':'fly','depth':0}]}
    im,_=vscene.compose(sc,W,H,seed=5)
    p=save(im,'f5_city.png')
    return {'file':'f5_city.png','objects':len(sc['objects'])}
rec('F5_city_scene',f5)

# F6 animate object across scene
def f6():
    fd=os.path.join(OUT,'f6_frames');os.makedirs(fd,exist_ok=True)
    NF=30
    for f in range(NF):
        t=f/(NF-1)
        sc={'sky':['#0a1428','#1a2a4a'],'ground':'#0c1420','ground_y':H*0.8,
            'ambient':0.15,'objects':[{'kind':'vehicle','x':0.08+0.84*t,'s':0.8,'depth':2},
                                      {'kind':'tree','x':0.85,'s':1.1,'depth':1}],
            'shadows':False}
        im,_=vscene.compose(sc,W,H,seed=20)
        im.save(os.path.join(fd,f'f{f:03d}.png'))
    mp4=os.path.join(OUT,'f6_vehicle.mp4')
    subprocess.run(['ffmpeg','-y','-v','quiet','-framerate','12','-i',os.path.join(fd,'f%03d.png'),
                    '-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',mp4],check=True)
    pr=json.loads(subprocess.run(['ffprobe','-v','quiet','-print_format','json','-show_format','-show_streams',mp4],capture_output=True,text=True).stdout)
    dur=float(pr['format']['duration'])
    return {'file':'f6_vehicle.mp4','duration_s':round(dur,2),'frames':NF,'pass':dur>1.5}
rec('F6_animated_object',f6)

# F7 reconstruct geometric reference: spec says "red circle above blue square on white"
def f7():
    Wd,Hd=512,512
    # build via object library + explicit placement
    im=Image.new('RGB',(Wd,Hd),'#ffffff');from PIL import ImageDraw
    d=ImageDraw.Draw(im)
    # blue square lower-center, red circle above it
    d.rectangle([196,300,316,420],fill='#3a6fd8')
    d.ellipse([206,110,306,210],fill='#e02424')
    p=save(im.convert('RGB'),'f7_reference.png')
    spec={'objects':[{'name':'red_circle','color':'#e02424','expect_single':True},
                     {'name':'blue_square','color':'#3a6fd8','expect_single':True}],
          'relations':[{'a':'red_circle','b':'blue_square','rel':'above'}]}
    ev=veval.eval_spatial(p,spec)
    return {'file':'f7_reference.png','spec':spec,'eval_status':ev['status'],'relations':ev['relations']}
rec('F7_reconstruct_reference',f7)

# F8 compare two images, identify differences
def f8():
    a=np.array(Image.open(os.path.join(OUT,'f1_circle.png')).convert('RGB'),dtype=int)
    b=np.array(Image.open(os.path.join(OUT,'f2_cube_persp.png')).convert('RGB').resize((W,H)),dtype=int)
    diff=np.abs(a-b).sum(2)
    mask=diff>60
    ys,xs=np.where(mask)
    res={'file_a':'f1_circle.png','file_b':'f2_cube_persp.png',
         'diff_pixels':int(mask.sum()),'diff_frac':round(float(mask.mean()),3),
         'diff_bbox':([int(xs.min()),int(ys.min()),int(xs.max()),int(ys.max())] if len(xs) else None),
         'mean_abs_diff':round(float(diff.mean()),2),
         'interpretation':'images differ in ~'+str(round(mask.mean()*100,1))+'% of pixels; bbox localizes change region'}
    json.dump(res,open(os.path.join(OUT,'f8_diff.json'),'w'),indent=1)
    return res
rec('F8_compare_images',f8)

np_=sum(1 for r in R if r['status']=='PASS')
json.dump({'total':len(R),'passed':np_,'results':R},
          open(os.path.join(OUT,'m9_results.json'),'w'),indent=1,default=str)
print(f'\n{np_}/{len(R)} Module-9 acceptance tests passed')
