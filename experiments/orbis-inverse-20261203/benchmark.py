"""Bounded inverse rendering feasibility, NOT an Orbis reconstruction.
Known synthetic target: hollow dielectric sphere, anisotropic rough-glass
inner volume, small colored core. Mitsuba path tracing, two train cameras,
one withheld camera, independent high-spp validation. No reference raster.
Gradient probe with PRB projective; derivative-free fit is a separate control.
"""
import os,json,time
from pathlib import Path
import numpy as np
from scipy.spatial import ConvexHull
from scipy.optimize import minimize
from PIL import Image,ImageDraw
import mitsuba as mi
import drjit as dr
mi.set_variant('llvm_ad_rgb')
if hasattr(dr,'set_thread_count'): dr.set_thread_count(4)
T=mi.ScalarTransform4f
OUT=Path('output');OUT.mkdir(exist_ok=True)
TRUE=np.array([.63,.40,.29,.12])
START=np.array([.46,.57,.41,.26])
LO=np.array([.32,.27,.19,.055]);HI=np.array([.76,.66,.48,.34])
N=302
i=np.arange(N);z=1-2*(i+.5)/N;phi=i*np.pi*(3-np.sqrt(5))
base=np.column_stack([np.sqrt(1-z*z)*np.cos(phi),np.sqrt(1-z*z)*np.sin(phi),z]).astype(np.float32)
faces=ConvexHull(base).simplices.copy()
for f in faces:
    a,b,c=base[f]
    if np.dot(np.cross(b-a,c-a),a)<0:f[[1,2]]=f[[2,1]]
ang=.38
ROT=np.array([[np.cos(ang),0,np.sin(ang)],[0,1,0],[-np.sin(ang),0,np.cos(ang)]],dtype=np.float32)
def vertices(x):return ((base*x[:3])@ROT.T).astype(np.float32)
def ply(path,v):
    with open(path,'w') as f:
        f.write('ply\nformat ascii 1.0\nelement vertex %d\nproperty float x\nproperty float y\nproperty float z\nelement face %d\nproperty list uchar int vertex_indices\nend_header\n'%(len(v),len(faces)))
        for p in v:f.write('%.8f %.8f %.8f\n'%tuple(p))
        for p in faces:f.write('3 %d %d %d\n'%tuple(p))
ply(OUT/'initial.ply',vertices(START))
# An HDR lighting map, never target imagery.
w,h=256,128
u=(np.arange(w)[None,:]+.5)/w;v=(np.arange(h)[:,None]+.5)/h
env=np.full((h,w,3),.08,dtype=np.float32)
for cx,cy,sx,sy,power,tint in [(.22,.32,.11,.21,3.8,[1,.83,.76]),(.71,.42,.045,.20,2.4,[.83,.90,1]),(.53,.78,.20,.08,1.8,[1,.75,.66])]:
    dx=np.minimum(abs(u-cx),1-abs(u-cx))/sx;dy=(v-cy)/sy
    env+=(power*np.exp(-.5*(dx*dx+dy*dy)))[...,None]*np.array(tint,dtype=np.float32)
mi.Bitmap(env).write(str(OUT/'studio.exr'))
def rgb(v):return {'type':'rgb','value':v}
def sensor(angle,size):
    a=np.deg2rad(angle)
    return mi.load_dict({'type':'perspective','fov':34,'to_world':T().look_at(origin=[3.9*np.sin(a),-3.9*np.cos(a),.28],target=[0,0,0],up=[0,0,1]),'film':{'type':'hdrfilm','width':size,'height':size,'pixel_format':'rgb','filter':{'type':'tent'},'sample_border':True},'sampler':{'type':'independent','sample_count':24}})
def make_scene():
    return mi.load_dict({
      'type':'scene','integrator':{'type':'path','max_depth':12,'rr_depth':8},
      'env':{'type':'envmap','filename':str(OUT/'studio.exr')},
      'outer':{'type':'sphere','radius':1.,'bsdf':{'type':'dielectric','int_ior':1.46,'ext_ior':1.}},
      'cavity':{'type':'sphere','radius':.975,'bsdf':{'type':'dielectric','int_ior':1.,'ext_ior':1.46}},
      'lens':{'type':'ply','filename':str(OUT/'initial.ply'),'bsdf':{'type':'roughdielectric','distribution':'ggx','alpha':float(START[3]),'int_ior':1.39,'ext_ior':1.,'specular_transmittance':rgb([.89,.68,.67])}},
      'core':{'type':'sphere','radius':.12,'center':[.04,0,-.015],'bsdf':{'type':'diffuse','reflectance':rgb([.46,.024,.065])}},
    })
scene=make_scene();params=mi.traverse(scene)
print('PARAMS',list(params.keys()),flush=True)
vk=next(k for k in params.keys() if k.startswith('lens.') and k.endswith(('vertex_positions','positions')))
ak=next(k for k in params.keys() if k.startswith('lens.') and k.endswith(('alpha.value','alpha')))
def set_x(x):
    v=vertices(x)
    params[vk]=mi.TensorXf(v) if isinstance(params[vk],mi.TensorXf) else mi.Float(v.ravel())
    params[ak]=mi.Float(float(x[3]))
    params.update()
angles=[0,55,115]
train=[sensor(a,48) for a in angles[:2]]
val=[sensor(a,96) for a in angles]
def render(s,spp,seed):
    a=np.array(mi.render(scene,sensor=s,spp=spp,seed=seed),dtype=np.float32)
    if not np.isfinite(a).all():raise RuntimeError('Nonfinite radiance')
    return a
def imgs(x,sensors,spp,seed):
    set_x(x)
    return [render(s,spp,seed+i*17) for i,s in enumerate(sensors)]
def tm(a):return np.log1p(np.maximum(a,0))
def score(a,b):return float(np.mean([(np.mean((tm(x)-tm(y))**2)) for x,y in zip(a,b)]))
def save(name,a):
    a=np.maximum(a,0);a=a/(1+a);a=np.clip(a**(1/2.2),0,1)
    Image.fromarray((a*255+.5).astype(np.uint8)).save(OUT/name)
# Independent high-SPP synthetic ground truth; same fixed noise seeds across
# candidate evaluations to reduce stochastic ranking error.
refs=imgs(TRUE,train,192,900)
start_val=imgs(START,val,128,300)
ref_val=imgs(TRUE,val,256,1800)
history=[]
best=[1e9,START.copy()]
def loss(x):
    x=np.array(x)
    y=score(imgs(x,train,32,31),refs)
    history.append({'x':x.tolist(),'loss':y})
    if y<best[0]:best[:]=[y,x.copy()]
    if len(history)%10==1:print('FIT',len(history),round(y,7),x.tolist(),'best',best[0],flush=True)
    return y
initial_loss=loss(START)
# A separate numerical control: do not rely on AD through specular paths.
result=minimize(loss,START,method='Powell',bounds=list(zip(LO,HI)),options={'maxfev':100,'maxiter':12,'xtol':.009,'ftol':.002})
fit=best[1]
# Evaluate recovered parameters on a held-out view with unseen seeds.
fit_val=imgs(fit,val,128,300)
for i in range(3):
    for name,arr in [('target',ref_val),('start',start_val),('fit',fit_val)]:
        save(f'{i}_{name}.png',arr[i])
base_err=[score([a],[b]) for a,b in zip(start_val,ref_val)]
fit_err=[score([a],[b]) for a,b in zip(fit_val,ref_val)]
e0=float(np.linalg.norm((START-TRUE)/(HI-LO)))
e1=float(np.linalg.norm((fit-TRUE)/(HI-LO)))
ply(OUT/'recovered.ply',vertices(fit))
# AD probe: gradient at a displaced geometry, vs central differences of
# independent-seed loss. This does not claim successful differentiable fitting.
ad={'status':'not_run'}
try:
    set_x(START)
    scalar=mi.Float(float(START[0]));dr.enable_grad(scalar)
    A=mi.Float(base[:,0]);B=mi.Float(base[:,1]*START[1]);C=mi.Float(base[:,2]*START[2])
    X=scalar*A
    pos=mi.Point3f(X*float(ROT[0,0])+C*float(ROT[0,2]),B,X*float(ROT[2,0])+C*float(ROT[2,2]))
    if isinstance(params[vk],mi.TensorXf):
        params[vk]=dr.column_stack([pos.x,pos.y,pos.z])
    else:params[vk]=dr.ravel(pos)
    params.update()
    integrator=mi.load_dict({'type':'prb_projective','max_depth':12,'rr_depth':8})
    im=mi.render(scene,params,sensor=train[0],integrator=integrator,spp=64,seed=71)
    target=mi.TensorXf(refs[0])
    residual=dr.log(1+dr.maximum(im,0))-dr.log(1+dr.maximum(target,0))
    objective=dr.mean(dr.sqr(residual))
    dr.backward(objective)
    grad=float(np.array(dr.grad(scalar)).ravel()[0])
    eps=.02;plus=START.copy();minus=START.copy();plus[0]+=eps;minus[0]-=eps
    fd=(score(imgs(plus,train[:1],192,71),refs[:1])-score(imgs(minus,train[:1],192,71),refs[:1]))/(2*eps)
    ad={'status':'completed','parameter':'lens axis X','projective_gradient':grad if np.isfinite(grad) else None,'finite_difference':fd,'same_direction':bool(np.isfinite(grad) and grad*fd>0)}
except Exception as exc:
    ad={'status':'error','detail':repr(exc)}
print('AD_PROBE',ad,flush=True)
report={'mitsuba':mi.__version__,'target':TRUE.tolist(),'initial':START.tolist(),'recovered':fit.tolist(),'parameters':['axis_x','axis_y','axis_z','GGX roughness'],'training_loss_initial':initial_loss,'training_loss_best':best[0],'validation_initial':base_err,'validation_recovered':fit_err,'held_out_reduction':1-fit_err[2]/max(base_err[2],1e-12),'parameter_error_initial':e0,'parameter_error_recovered':e1,'evaluations':len(history),'optimizer':str(result.message),'ad_probe':ad}
report['bounded_fit_pass']=bool(best[0]<initial_loss*.75 and sum(fit_err)<sum(base_err)*.75 and fit_err[2]<base_err[2]*.8 and e1<e0*.65)
report['orbis_fidelity_pass']=False
(OUT/'report.json').write_text(json.dumps(report,indent=2))
(OUT/'history.json').write_text(json.dumps(history,indent=2))
board=Image.new('RGB',(3*240+16,3*240+52),'#171519');d=ImageDraw.Draw(board)
for c,label in enumerate(['KNOWN TARGET','INITIAL','RECOVERED']):d.text((8+c*240,8),label,fill='white')
for i in range(3):
    for j,key in enumerate(['target','start','fit']):
        im=Image.open(OUT/f'{i}_{key}.png').resize((232,232))
        board.paste(im,(8+j*240,30+i*240))
d.text((8,3*240+35),'Rows: training 0 deg, 55 deg; withheld 115 deg. Synthetic test, NOT Orbis.',fill='white')
board.save(OUT/'comparison.jpg',quality=90)
print('RESULT',json.dumps(report),flush=True)
