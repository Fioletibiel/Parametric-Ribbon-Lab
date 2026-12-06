"""Actual Orbis reference fit, bounded CPU Mitsuba 3.7 study.
Reference: Approved Visual Reference / Reconstruction Target, original
1672x941 board, crop (327,85,1087,845), 24x24 luma/red feature grid.
No RGB reference or image texture in the scene. Reference descriptors
are stored only as the optimization target. One-view fit is ambiguous.
"""
import base64,zlib,json,re,sys,time
from pathlib import Path
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import minimize
from PIL import Image,ImageDraw
import mitsuba as mi
import drjit as dr
mi.set_variant('llvm_ad_rgb')
if hasattr(dr,'set_thread_count'): dr.set_thread_count(4)
T=mi.ScalarTransform4f
OUT=Path('output');OUT.mkdir(exist_ok=True)
target=np.frombuffer(zlib.decompress(base64.b64decode('eNo9k0tPG1cYhiU8c+Z4ZjyeMXPz3Dx3z4xtxvb4HnOzAYHBgE1KSwMhYFKUqlkQpZtChFCVKr0oSTfpplUWUXdVllUXVfsH+hfarvof2l0HFtGzfZ/vPd+RPjmhJJQpNaEiGpq7BmhABSp6A1CADGRUQmISWeQaZUpJyLGjJjRERw1UAzpqYzZmAP0mqQDlXV5MiAl9KodoSA41gAMczIVtskd2yBYxoLbTQ6pO6NhNS+zE+RjzBgsEMI9HqUN6TBaBg4agAALsVnJAdAgHatg7I2GhDpoHM3iDmQhv2Zf0NpyDEZaPnQJo4QNyj1xLuYSCaZgMrg0NsdASrKUv5f/Qf4Sn/D1ym7pFLBCr6V32SDwW74sPxTtKKSPDHJDQLFrFSiBIbnF/T/9L/Ka/Fr+VPsgM6a3McmaeWeSXpFVlWzqQP/UbogzVuGEOVmEJv+B/d36y3kpvhDE1R/boPG7gDfbEfxW9aj1q7uTv2F8EPqtAGejxe/rECXupXk0fpSqwgc9SDl4gN7JnhWflS/22WlMrcqhdVU5NFtfizXzQJdbojzO79Cq1wSyxncyY35fXpZAVqCSZxCmCoXi2HpyV1HjvIihiG8w6O+LO9c/dz5wn9pV1otY5nckyIp/LaaakCbKkW/m2YaVkYCFF7Nz42nkj/2X/6fzhPbcHQjHt0ibvh53VoCHboqL4dsVUZVKP5ztIAX7vvHQm+nvsRDhUB3JXrAh5qdAa7NVagphVnKY3G+Q9rka7yev5DfiVFvA5WiJkXMZ1qsRX7UavtaEFGdW0mqXV8vveiXts3uPcpALyyAy6wxZoAxrQTpqkynCi0vQ2pSisnDQeVyfWrrTB9bkFej6lYxoIUA9pkc2MQ1i4S9uC7jS31x8Mlr5s/1z9sXhhHckjfiUzZFdoH9exHAgQH6nBddFKBXQolp3ZlYP9u5tnCxOvr3bkoXJsPrbPjdfWkDWABXSsiM7EDf1MW9Ezkm6XSmHRi7zAUIUc7TIVdlHscs/MX61yysWc+CZqoALKoIT0sptGURREh/PYIuszNuVSNWZZ6HIfKT/kt1gXBtABFrpFLuOzySasgnX1ReFAMskcoeAqbpI+FdE94TvzF3Nn2ocVvJyM8Bk8gi3Yhs1kBAvoSuZCu692+ZrQUXraUN3SHpjfyIukl6wSERkRJdyMb2KJHKUn7EN+wg3oBXo/u+fsl8/Lz8Pz8sheFuamN7m7wof8GlMnfWhjY2aPPZWeWi/cQ3WRrwuh2p4ZrT0ZX45Hg/lKx55TBtInucv4X2/zfcZLRmQ5VaY6010hn86lTdZR/aC9cLr7aG++Xwo9t2hUlTpfZ0OqRoWkjv0PCBO7pw==')),np.uint8).reshape(24,24,2)/255.
xx,yy=np.meshgrid((np.arange(24)+.5)/24*2-1,(np.arange(24)+.5)/24*2-1)
mask=xx*xx+yy*yy<.815**2
# Read exact previously archived source control cages, not a rendered image.
src=Path(sys.argv[1]).read_text()
raw=re.search(r"RAW\s*=\s*['\"]([^'\"]+)['\"]",src).group(1)
cages=json.loads(zlib.decompress(base64.b64decode(raw)))
base=[]
for i,item in enumerate(cages):
    g=np.array(item['verts'],dtype=float).reshape(12,5,3)
    for k in range(12):
        front=1 if k<7 else .6 if k in (7,11) else 0
        delta=.45*front if i==0 else -.4*(1-front) if i==2 else -.23*front if i==3 else 0
        g[k,:,1]+=delta*np.sqrt(np.maximum(0,1-g[k,:,0]**2-g[k,:,2]**2))
    base.append(g)
# Bounded topology comparison: four periodic surfaces vs same four plus
# a smaller independent rear fold. Not an unconstrained topology recovery.
NU,NV=36,11
def smooth(g):
    a=CubicSpline(np.arange(13),np.concatenate([g,g[:1]],axis=0),bc_type='periodic',axis=0)(np.arange(NU)*12/NU)
    return CubicSpline(np.arange(5),a,axis=1)(np.linspace(0,4,NV))
def surface(g):
    a=smooth(g);du=np.roll(a,-1,axis=0)-np.roll(a,1,axis=0)
    dv=np.gradient(a,axis=1);n=np.cross(du,dv)
    n/=np.maximum(np.linalg.norm(n,axis=2,keepdims=True),1e-8)
    return a,n
def topology():
    f=[];N=NU*NV
    for i in range(NU):
        for j in range(NV-1):
            a=i*NV+j;b=((i+1)%NU)*NV+j
            for tri in [(a,b,b+1),(a,b+1,a+1)]:
                f.extend([tri,tuple(k+N for k in tri[::-1])])
        for j in [0,NV-1]:
            a=i*NV+j;b=((i+1)%NU)*NV+j
            ts=[(b,a,a+N),(b,a+N,b+N)]
            if j:ts=[t[::-1] for t in ts]
            f.extend(ts)
    return np.array(f)
F=topology()
def mesh(g):
    a,n=surface(g)
    return np.concatenate([(a+.0015*n).reshape(-1,3),(a-.0015*n).reshape(-1,3)],axis=0).astype(np.float32)
def write_ply(path,v,f):
    with open(path,'w') as q:
        q.write('ply\nformat ascii 1.0\nelement vertex %d\nproperty float x\nproperty float y\nproperty float z\nelement face %d\nproperty list uchar int vertex_indices\nend_header\n'%(len(v),len(f)))
        for p in v:q.write('%.7f %.7f %.7f\n'%tuple(p))
        for p in f:q.write('3 %d %d %d\n'%tuple(p))
def studio():
    w,h=256,128
    u=(np.arange(w)[None,:]+.5)/w;v=(np.arange(h)[:,None]+.5)/h
    a=np.full((h,w,3),.045,dtype=np.float32)
    for cx,cy,sx,sy,power,tint in [(.22,.32,.11,.21,4.5,[1,.92,.85]),(.71,.42,.045,.20,3.8,[1,.87,.82]),(.53,.78,.20,.08,2.4,[1,.81,.76])]:
        dx=np.minimum(abs(u-cx),1-abs(u-cx))/sx;dy=(v-cy)/sy
        a+=(power*np.exp(-.5*(dx*dx+dy*dy)))[...,None]*np.array(tint,dtype=np.float32)
    mi.Bitmap(a).write(str(OUT/'studio.exr'))
studio()
def sensor(angle,size):
    a=np.deg2rad(angle)
    return mi.load_dict({'type':'perspective','fov':30,'to_world':T().look_at(origin=[4.65*np.sin(a),-4.65*np.cos(a),0],target=[0,0,0],up=[0,0,1]),'film':{'type':'hdrfilm','width':size,'height':size,'pixel_format':'rgb','filter':{'type':'tent'},'sample_border':True},'sampler':{'type':'independent','sample_count':16}})
def rgb(v):return {'type':'rgb','value':v}
def display(im,exposure):
    return np.clip((np.maximum(im,0)*np.exp(exposure)/(1+np.maximum(im,0)*np.exp(exposure)))**(1/2.2),0,1)
def features(im,exposure):
    a=display(im,exposure)
    a=np.array(Image.fromarray(np.uint8(a*255+.5)).resize((24,24),Image.Resampling.BOX))/255.
    return np.stack([a@np.array([.2126,.7152,.0722]),np.maximum(0,a[:,:,0]-(a[:,:,1]+a[:,:,2])/2)],axis=-1)
def error(f):
    diff=f-target
    # Compare local red and brightness fields, plus gradient magnitude.
    g=np.diff(f[:,:,0],axis=0)-np.diff(target[:,:,0],axis=0)
    h=np.diff(f[:,:,0],axis=1)-np.diff(target[:,:,0],axis=1)
    return float(np.mean(diff[:,:,0][mask]**2)+2.5*np.mean(diff[:,:,1][mask]**2)+.35*(np.mean(g[mask[:-1]&mask[1:]]**2)+np.mean(h[mask[:,:-1]&mask[:,1:]]**2)))
def save(name,im,e):
    Image.fromarray(np.uint8(display(im,e)*255+.5)).save(OUT/name)
def family(n):
    grids=[g.copy() for g in base]
    if n==5:
        g=base[0].copy()*.83;g[:,:,1]+=.14;g[:,:,2]-=.16
        grids.append(g)
    d={'type':'scene','integrator':{'type':'path','max_depth':20,'rr_depth':10},
       'env':{'type':'envmap','filename':str(OUT/'studio.exr')},
       'outer':{'type':'sphere','radius':1.,'bsdf':{'type':'dielectric','int_ior':1.46,'ext_ior':1.}},
       'cavity':{'type':'sphere','radius':.982,'bsdf':{'type':'dielectric','int_ior':1.,'ext_ior':1.46}}}
    # Transmissive solid film walls. Burgundy film has absorptive tint;
    # no diffuse red plastic or raster mapped to the geometry.
    for i,g in enumerate(grids):
        p=OUT/f'family{n}_initial_{i}.ply';write_ply(p,mesh(g),F)
        d[f'film{i}']={'type':'ply','filename':str(p),'bsdf':{'type':'roughdielectric','distribution':'ggx','alpha':.16,'int_ior':1.38,'ext_ior':1.,'specular_transmittance':rgb([.99,.91,.89] if i!=2 else [.98,.58,.64])}}
    # Do not merge meshes/materials: each membrane must remain independently adjustable.
    sc=mi.load_dict(d, optimize=False);p=mi.traverse(sc)
    print('SCENE_PARAMETERS',n,list(p.keys()),flush=True)
    print('SCENE_SHAPES',n,[shape.id() for shape in sc.shapes()],flush=True)
    keys=[next(k for k in p.keys() if k.startswith(f'film{i}.') and k.endswith(('vertex_positions','positions'))) for i in range(n)]
    rough=[next(k for k in p.keys() if k.startswith(f'film{i}.') and k.endswith('alpha.value')) for i in range(n)]
    # For each layer: vertical shift, depth shift, fold rotation about X.
    # Shared roughness and exposure. Bounded parameters preserve topology.
    x0=np.zeros(n*3+2);x0[-2]=.16;x0[-1]=0.
    bounds=[(-.18,.18),(-.20,.20),(-.40,.40)]*n+[(.035,.40),(-1.6,.6)]
    def shape(i,x):
        g=grids[i].copy()
        dz,dy,a=x[i*3:i*3+3]
        y,z=g[:,:,1].copy(),g[:,:,2].copy()
        g[:,:,1]=np.cos(a)*y-np.sin(a)*z+dy
        g[:,:,2]=np.sin(a)*y+np.cos(a)*z+dz
        # Smooth global uniform contraction keeps the complete cage inside.
        r=np.linalg.norm(g,axis=2).max()
        g*=min(1.,.945/max(r,1e-6))
        return g
    def update(x):
        for i,k in enumerate(keys):
            p[k]=mi.Float(mesh(shape(i,x)).ravel())
            p[rough[i]]=mi.Float(float(x[-2]))
        p.update()
    s=sensor(0,48);sv=sensor(0,128)
    def render(s,spp,seed):
        a=np.array(mi.render(sc,sensor=s,spp=spp,seed=seed),dtype=np.float32)
        if not np.isfinite(a).all():raise RuntimeError('Nonfinite radiance')
        return a
    history=[];best=[float('inf'),x0.copy()]
    def loss(x):
        x=np.array(x);update(x)
        val=error(features(render(s,16,19),x[-1]))
        penalty=.002*np.mean(x[:-2]**2)
        y=val+penalty
        history.append({'loss':val,'regularized':y,'parameters':x.tolist()})
        if y<best[0]:best[:]=[y,x.copy()]
        if len(history)%20==1:print('FIT',n,len(history),y,'best',best[0],flush=True)
        return y
    update(x0);initial=render(sv,128,301)
    save(f'{n}_initial.png',initial,x0[-1]);initial_error=error(features(initial,x0[-1]))
    loss(x0)
    # First tune global optics/exposure; then jointly fit actual 3D surfaces.
    def optical(y):
        x=x0.copy();x[-2:]=y;return loss(x)
    minimize(optical,x0[-2:],method='Powell',bounds=bounds[-2:],options={'maxfev':26,'xtol':.02})
    start=best[1].copy()
    minimize(loss,start,method='Powell',bounds=bounds,options={'maxfev':210,'maxiter':8,'xtol':.03,'ftol':.002})
    x=best[1];update(x)
    # Independent random seed and higher sample count; no claim of held-out
    # ground truth since no calibrated side reference exists.
    final=render(sv,128,301);save(f'{n}_fit.png',final,x[-1])
    final_error=error(features(final,x[-1]))
    for angle in [35,90]:
        save(f'{n}_side{angle}.png',render(sensor(angle,128),96,701+angle),x[-1])
    for i in range(n):
        write_ply(OUT/f'{n}_fit_{i}.ply',mesh(shape(i,x)),F)
    rep={'family':n,'initial_error':initial_error,'fit_error':final_error,'reduction':1-final_error/max(initial_error,1e-12),'evaluations':len(history),'parameters':x.tolist(),'training_best':best[0],'target':'original approved board, coarse luma and red descriptors','visual_approval':False,'side_ground_truth':False,'scope':'bounded dark still fit, not final optics or animation'}
    (OUT/f'{n}_report.json').write_text(json.dumps(rep,indent=2))
    (OUT/f'{n}_history.json').write_text(json.dumps(history))
    print('RESULT',json.dumps(rep),flush=True)
    return rep
reports=[family(n) for n in [4,5]]
(OUT/'report.json').write_text(json.dumps(reports,indent=2))
board=Image.new('RGB',(800,480),'#151418');d=ImageDraw.Draw(board)
for c,label in enumerate(['INITIAL','FIT','35 DEG','90 DEG']):d.text((8+c*198,8),label,fill='white')
for row,n in enumerate([4,5]):
    for c,k in enumerate(['initial','fit','side35','side90']):
        board.paste(Image.open(OUT/f'{n}_{k}.png').resize((190,190)),(8+c*198,36+row*216))
    d.text((8,227+row*216),f'{n} surfaces / error reduction {reports[row]["reduction"]:.1%}',fill='white')
board.save(OUT/'comparison.jpg',quality=90)
print('COMPLETE',json.dumps(reports),flush=True)
