"""Orbis SubD / optical completion, static visual gate.
Load the existing collision-corrected editable scene. Replace diagnostic
materials with thin dielectric surfaces, true glass wall, absorption,
surface-bound emission and a continuous HDR studio. No reference raster.
Blender 4.5 LTS / Cycles.
"""
import bpy, math, sys, json
import numpy as np
from pathlib import Path
from mathutils import Vector

args=sys.argv[sys.argv.index('--')+1:]
out=Path(args[0]).resolve();out.mkdir(parents=True,exist_ok=True)
theme=args[1];light=theme=='light'
size=int(args[2]) if len(args)>2 else 800
samples=int(args[3]) if len(args)>3 else 192
sc=bpy.context.scene
sc.render.engine='CYCLES';sc.cycles.device='CPU'
sc.cycles.samples=samples
sc.cycles.use_adaptive_sampling=True
sc.cycles.adaptive_threshold=.025
sc.cycles.adaptive_min_samples=32
sc.cycles.use_denoising=True
sc.cycles.denoiser='OPENIMAGEDENOISE'
sc.cycles.max_bounces=24
sc.cycles.transmission_bounces=20
sc.cycles.glossy_bounces=8
sc.cycles.transparent_max_bounces=16
sc.cycles.diffuse_bounces=4
sc.cycles.sample_clamp_indirect=8
sc.render.resolution_x=size;sc.render.resolution_y=size;sc.render.resolution_percentage=100
sc.render.image_settings.file_format='PNG';sc.render.image_settings.color_mode='RGB'
sc.render.film_transparent=False
sc.view_settings.view_transform='AgX'
sc.view_settings.look='AgX - Medium High Contrast' if not light else 'AgX - Medium Low Contrast'
sc.view_settings.exposure=-.25 if not light else -.05
sc.use_nodes=False

def inp(n,k,v):
    if k in n.inputs:n.inputs[k].default_value=v
def shader(name):
    m=bpy.data.materials.new(name);m.use_nodes=True
    n=m.node_tree.nodes;n.clear()
    return m,n,m.node_tree.links.new,n.new('ShaderNodeOutputMaterial')
def mathnode(n,L,op,a,b=None):
    k=n.new('ShaderNodeMath');k.operation=op
    for i,v in enumerate((a,b)):
        if v is None:continue
        if isinstance(v,(int,float)):k.inputs[i].default_value=v
        else:L(v,k.inputs[i])
    return k.outputs[0]
def ramp(n,L,socket,stops):
    r=n.new('ShaderNodeValToRGB')
    r.color_ramp.interpolation='EASE'
    for i,(p,c) in enumerate(stops):
        el=r.color_ramp.elements[i] if i<2 else r.color_ramp.elements.new(p)
        el.position=p;el.color=c
    L(socket,r.inputs['Fac']);return r.outputs['Color']

# Continuous floating point environment. These are lights, not image-based
# geometry. Broad elongated gaussian studio panels produce graduated reflections.
def world():
    w,h=1024,512
    phi=(np.arange(w,dtype=np.float32)+.5)/w*2*np.pi-np.pi
    theta=(np.arange(h,dtype=np.float32)+.5)/h*np.pi
    x=np.sin(theta[:,None])*np.cos(phi[None,:])
    y=np.sin(theta[:,None])*np.sin(phi[None,:])
    z=np.broadcast_to(-np.cos(theta[:,None]),(h,w))
    xyz=np.stack([x,y,z],axis=-1)
    base=np.array([.055,.042,.044] if not light else [.42,.36,.33],dtype=np.float32)
    rgb=np.broadcast_to(base,(h,w,3)).copy()
    # Direction, angular widths along tangent axes, peak radiance and tint.
    panels=[
      ((-1,-1.7,1.15),.19,.67,7.8,(1,.91,.85)),
      ((1.2,-.4,.30),.10,.63,4.0,(1,.83,.80)),
      ((.1,1.0,1.3),.45,.24,4.5,(1,.94,.88)),
      ((-.45,-.5,-1.0),.48,.085,2.4,(1,.76,.72)),
      ((.1,-1.0,.07),.36,.42,.18,(1,.95,.94))]
    for direction,wu,wv,power,tint in panels:
        d=np.array(direction,dtype=np.float32);d/=np.linalg.norm(d)
        a=np.cross(d,np.array([0,0,1],dtype=np.float32));a/=np.linalg.norm(a)
        b=np.cross(a,d)
        forward=np.sum(xyz*d,axis=-1)
        u=np.sum(xyz*a,axis=-1)/np.maximum(.05,forward)
        v=np.sum(xyz*b,axis=-1)/np.maximum(.05,forward)
        value=np.exp(-.5*((u/wu)**2+(v/wv)**2))*np.maximum(forward,0)**3
        rgb+=value[...,None]*np.array(tint,dtype=np.float32)*power*(.67 if light else 1)
    if light:
        # Broad dark negative fill, a studio flag visible in the glass.
        d=np.array([.25,-1,.10],dtype=np.float32);d/=np.linalg.norm(d)
        f=np.maximum(0,np.sum(xyz*d,axis=-1))**12
        rgb*=1-.78*f[...,None]
    rgba=np.ones((h,w,4),dtype=np.float32);rgba[:,:,:3]=rgb
    im=bpy.data.images.new('Generated HDR studio / '+theme,width=w,height=h,float_buffer=True)
    im.pixels.foreach_set(rgba.ravel());im.update();im.pack()
    W=bpy.data.worlds.new('Studio / '+theme);W.use_nodes=True
    n=W.node_tree.nodes;n.clear();L=W.node_tree.links.new
    env=n.new('ShaderNodeTexEnvironment');env.image=im
    bg=n.new('ShaderNodeBackground');L(env.outputs['Color'],bg.inputs['Color'])
    cam=n.new('ShaderNodeBackground')
    cam.inputs['Color'].default_value=(.022,.016,.019,1) if not light else (.66,.60,.56,1)
    path=n.new('ShaderNodeLightPath');mix=n.new('ShaderNodeMixShader')
    L(path.outputs['Is Camera Ray'],mix.inputs[0]);L(bg.outputs[0],mix.inputs[1]);L(cam.outputs[0],mix.inputs[2])
    o=n.new('ShaderNodeOutputWorld');L(mix.outputs[0],o.inputs['Surface']);sc.world=W

def membrane(name,i):
    m,n,L,o=shader(name)
    p=n.new('ShaderNodeBsdfPrincipled')
    tint=[(.82,.77,.74,1),(.94,.88,.84,1),(.70,.56,.58,1),(.91,.86,.81,1)][i]
    inp(p,'Base Color',tint)
    inp(p,'Metallic',0)
    inp(p,'Transmission Weight',1)
    inp(p,'IOR',1.40 if i!=2 else 1.44)
    inp(p,'Roughness',.18 if i!=2 else .13)
    inp(p,'Coat Weight',0)
    inp(p,'Specular IOR Level',.5)
    uv=n.new('ShaderNodeTexCoord');sep=n.new('ShaderNodeSeparateXYZ');L(uv.outputs['UV'],sep.inputs[0])
    # Delicate periodic microrelief across the membrane, follows the mesh
    # instead of drawing a screen-space wireframe.
    phase=mathnode(n,L,'MULTIPLY',sep.outputs['Y'],2*math.pi*53)
    wave=mathnode(n,L,'SINE',phase)
    bump=n.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.10
    bump.inputs['Distance'].default_value=.00065
    L(wave,bump.inputs['Height']);L(bump.outputs['Normal'],p.inputs['Normal'])
    if i==2:
        # One narrow emissive band in UV, physically attached to the surface.
        # The rest of the membrane remains a neutral transmissive dielectric.
        d=mathnode(n,L,'SUBTRACT',sep.outputs['Y'],.82)
        q=mathnode(n,L,'MULTIPLY',d,d)
        e=mathnode(n,L,'EXPONENT',mathnode(n,L,'MULTIPLY',q,-2400))
        shoulder=mathnode(n,L,'EXPONENT',mathnode(n,L,'MULTIPLY',q,-170))
        strength=mathnode(n,L,'ADD',mathnode(n,L,'MULTIPLY',e,3.8 if not light else 2.8),mathnode(n,L,'MULTIPLY',shoulder,.20))
        inp(p,'Emission Color',(1,.023,.075,1))
        L(strength,p.inputs['Emission Strength'])
        color=ramp(n,L,shoulder,[(0,tint),(1,(.60,.045,.095,1))])
        L(color,p.inputs['Base Color'])
    L(p.outputs[0],o.inputs['Surface'])
    return m

# Reuse EXACTLY the corrected quad cages. Give each a physically closed wall.
sheets=sorted([o for o in sc.objects if o.type=='MESH' and any(m.type=='SUBSURF' for m in o.modifiers)],key=lambda o:list(bpy.data.objects).index(o))
# Material color in archived clay scene identifies the original index, avoiding
# alphabetical ordering ambiguities.
clay=[(.42,.37,.35),(.71,.64,.56),(.31,.28,.29),(.61,.55,.49)]
def idx(o):
    c=o.data.materials[0].node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value[:3]
    return min(range(4),key=lambda i:sum((c[k]-clay[i][k])**2 for k in range(3)))
assert len(sheets)==4
for ob in sheets:
    i=idx(ob)
    ob.data.materials.clear();ob.data.materials.append(membrane('Thin dielectric / '+str(i),i))
    mod=ob.modifiers.new('Physical film wall','SOLIDIFY');mod.thickness=.0035;mod.offset=0
    mod.use_even_offset=True
    ob.hide_render=False
for ob in list(sc.objects):
    if ob.type=='LIGHT' or ob.name.startswith('Optical envelope / construction guide'):
        bpy.data.objects.remove(ob,do_unlink=True)

# Closed air/glass/air wall with refraction and low absorption. No transparent
# alpha/Fresnel substitution for the glass.
bpy.ops.mesh.primitive_uv_sphere_add(radius=1,segments=160,ring_count=96)
shell=bpy.context.object;shell.name='Optical envelope / genuine dielectric wall'
for f in shell.data.polygons:f.use_smooth=True
wall=shell.modifiers.new('Glass wall 0.018 radius','SOLIDIFY');wall.thickness=.018;wall.offset=-1
wall.use_even_offset=True
m,n,L,o=shader('Clear low-iron optical glass')
g=n.new('ShaderNodeBsdfGlass')
g.inputs['Color'].default_value=(.99,.985,.98,1)
g.inputs['Roughness'].default_value=.022
g.inputs['IOR'].default_value=1.46
L(g.outputs[0],o.inputs['Surface'])
v=n.new('ShaderNodeVolumeAbsorption')
v.inputs['Color'].default_value=(.84,.77,.76,1)
v.inputs['Density'].default_value=.16
L(v.outputs[0],o.inputs['Volume'])
shell.data.materials.append(m)

# Product studio, floor reflection actually rendered, not CSS ring.
world()
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-1.075))
floor=bpy.context.object;floor.name='Studio / reflective ground'
mat=bpy.data.materials.new('Ground / '+theme);mat.use_nodes=True
p=mat.node_tree.nodes.get('Principled BSDF')
inp(p,'Base Color',(.027,.020,.023,1) if not light else (.67,.60,.55,1))
inp(p,'Roughness',.34 if not light else .39)
inp(p,'Metallic',.0)
floor.data.materials.append(mat)
cam=sc.camera
cam.location=(0,-6,.12)
cam.rotation_euler=(Vector((0,0,-.045))-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.type='ORTHO';cam.data.ortho_scale=2.50
sc.frame_set(1)
bpy.context.view_layer.update()
# Verify actual evaluated containment and pair intersection after adding thickness.
from mathutils.bvhtree import BVHTree
deps=bpy.context.evaluated_depsgraph_get()
trees=[BVHTree.FromObject(ob,deps) for ob in sheets]
overlaps=[]
for i in range(len(trees)):
    for j in range(i+1,len(trees)):
        overlaps.append({'pair':[sheets[i].name,sheets[j].name],'contacts':len(trees[i].overlap(trees[j]))})
report={'theme':theme,'source_cages':len(sheets),'shell_ior':1.46,'shell_wall':.018,'film_wall':.0035,'mesh_intersections_eval':overlaps,'samples':samples,'resolution':size,'source_raster':False,'visual_approval':False}
(out/(theme+'_optics.json')).write_text(json.dumps(report,indent=2))
sc.render.filepath=str(out/(theme+'_beauty.png'))
bpy.ops.wm.save_as_mainfile(filepath=str(out/(theme+'_optical.blend')))
print('OPTICAL_QA',json.dumps(report),flush=True)
bpy.ops.render.render(write_still=True)
print('COMPLETE',theme,flush=True)
