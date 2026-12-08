"""Independent Orbis construction: coherent multi-stage advection of seeded
filament sheets. No imported artwork, images or third-party Blender assets.
Technique-level inspiration: Entagma Noise Advection (audited in run 48092124810).
Blender 4.5 LTS; output is an editable scene and diagnostic frames, not a mockup.
"""
import bpy, math, sys, json, hashlib
from pathlib import Path
import numpy as np
from mathutils import Vector

OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve()
OUT.mkdir(parents=True,exist_ok=True)
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
scene.frame_start=1; scene.frame_end=145; scene.render.fps=24
scene.render.engine='CYCLES'; scene.cycles.device='CPU'
scene.cycles.samples=48; scene.cycles.use_denoising=True
scene.cycles.transparent_max_bounces=24
scene.cycles.max_bounces=10
scene.render.resolution_x=scene.render.resolution_y=900
scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.view_settings.view_transform='AgX'
scene.world.use_nodes=True
world=scene.world.node_tree.nodes.get('Background')
world.inputs['Strength'].default_value=.45
PEARL=(1.0,.83,.68); RED=(.55,.022,.065)
# Invertible radius-preserving twist maps. Each stage is ten finite
# advection substeps along an analytic tangential velocity field.
# These act on ALL sheets together, not independently distorted strips.
STAGES=[
 ((1,.14,.12),1.75,2.7,.09),
 ((.20,.95,.25),.88,2.4,-.17),
 ((.42,-.22,.88),.66,3.0,.12),
 ((.93,.31,-.27),-1.10,3.7,-.08),
 ((-.25,.46,.85),.47,2.9,.17),
]
def advect(seed,phase):
    p=seed.copy()
    for i,(axis,gain,freq,offset) in enumerate(STAGES):
        a=np.array(axis,dtype=float); a/=np.linalg.norm(a)
        # Rotation angle depends only on the conserved axial coordinate.
        # Rodrigues rotation gives a stable, reversible update.
        k=p@a
        angle=(gain+.075*math.sin(phase+i*.87))*np.tanh(freq*(k+offset+.025*math.cos(phase+i)))/10
        c=np.cos(angle)[:,None]; s=np.sin(angle)[:,None]
        for j in range(10):
            p=p*c+np.cross(a,p)*s+(k[:,None]*a)*(1-c)
    assert np.isfinite(p).all()
    assert np.max(np.abs(np.linalg.norm(p,axis=1)-np.linalg.norm(seed,axis=1)))<1e-10
    return p[:,[0,2,1]]*np.array([1,-1,1])

def seed_sheet(z,center,width,slope,n,m):
    u=np.linspace(-1,1,n); v=np.linspace(-1,1,m)
    U,V=np.meshgrid(u,v)
    # Broad lens-shaped seed, asymmetrical, with gently tapered tips.
    x=U*.91*np.sqrt(1-z*z)
    envelope=np.sqrt(np.maximum(.02,.99**2-x*x-z*z))
    y=envelope*(center+slope*U+width*V*(.83+.17*np.cos(np.pi*U)))
    p=np.stack([x,y,np.full_like(x,z)],axis=-1).reshape(-1,3)
    assert np.max(np.linalg.norm(p,axis=1))<.995
    return p,U.ravel(),V.ravel()

def mat_nodes(name):
    m=bpy.data.materials.new(name);m.use_nodes=True
    nt=m.node_tree; nt.nodes.clear()
    out=nt.nodes.new('ShaderNodeOutputMaterial')
    return m,nt,out
def node(nt,t):return nt.nodes.new(t)
def link(nt,a,b):nt.links.new(a,b)
def calc(nt,op,a,b=None):
    n=node(nt,'ShaderNodeMath');n.operation=op
    for i,x in enumerate((a,b)):
        if x is None:continue
        if isinstance(x,(float,int)):n.inputs[i].default_value=x
        else:link(nt,x,n.inputs[i])
    return n.outputs[0]
def attr(nt,name):
    n=node(nt,'ShaderNodeAttribute');n.attribute_name=name
    return n.outputs['Fac']
def mix(nt,out,fac,bsdf1,bsdf2):
    n=node(nt,'ShaderNodeMixShader')
    if isinstance(fac,(float,int)):n.inputs[0].default_value=fac
    else:link(nt,fac,n.inputs[0])
    link(nt,bsdf1,n.inputs[1]);link(nt,bsdf2,n.inputs[2])
    link(nt,n.outputs[0],out.inputs['Surface'])
def optical_material(name,color,fiber):
    m,nt,out=mat_nodes(name)
    transparent=node(nt,'ShaderNodeBsdfTransparent')
    e=node(nt,'ShaderNodeEmission');e.inputs['Color'].default_value=(*color,1)
    strength=attr(nt,'intensity')
    if fiber:
        link(nt,calc(nt,'MULTIPLY',strength,2.7 if color==PEARL else 4.5),e.inputs['Strength'])
        mix(nt,out,.72,transparent.outputs[0],e.outputs[0])
    else:
        geo=node(nt,'ShaderNodeNewGeometry')
        dot=node(nt,'ShaderNodeVectorMath');dot.operation='DOT_PRODUCT'
        link(nt,geo.outputs['Normal'],dot.inputs[0]);link(nt,geo.outputs['Incoming'],dot.inputs[1])
        grazing=calc(nt,'POWER',calc(nt,'SUBTRACT',1,calc(nt,'ABSOLUTE',dot.outputs['Value'])),2.3)
        f=calc(nt,'MULTIPLY',strength,calc(nt,'ADD',.025,calc(nt,'MULTIPLY',grazing,.38)))
        e.inputs['Strength'].default_value=1.2
        # A grazing-weighted semi-transparent optical veil, not solid plastic.
        mix(nt,out,f,transparent.outputs[0],e.outputs[0])
    return m
materials={}
for tag,color in [('pearl',PEARL),('red',RED)]:
    materials[tag]=[optical_material(tag+' / optical veil',color,False),optical_material(tag+' / optical filaments',color,True)]

def make_mesh(name,xyz,edges,faces,attributes,material=None):
    mesh=bpy.data.meshes.new(name);mesh.from_pydata(xyz.tolist(),edges,faces);mesh.update()
    for attrname,data in attributes.items():
        a=mesh.attributes.new(attrname,'FLOAT','POINT');a.data.foreach_set('value',np.asarray(data,dtype=np.float32))
    obj=bpy.data.objects.new(name,mesh);scene.collection.objects.link(obj)
    if material:mesh.materials.append(material)
    for face in mesh.polygons:face.use_smooth=True
    return obj

def filament_nodes(obj,material):
    mod=obj.modifiers.new('Filament optical cross section','NODES')
    nt=bpy.data.node_groups.new(obj.name+' / curves','GeometryNodeTree');mod.node_group=nt
    nt.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry')
    nt.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
    gi=node(nt,'NodeGroupInput');go=node(nt,'NodeGroupOutput')
    conv=node(nt,'GeometryNodeMeshToCurve');link(nt,gi.outputs['Geometry'],conv.inputs['Mesh'])
    radius=node(nt,'GeometryNodeInputNamedAttribute');radius.data_type='FLOAT';radius.inputs['Name'].default_value='fiber_radius'
    setr=node(nt,'GeometryNodeSetCurveRadius');link(nt,conv.outputs['Curve'],setr.inputs['Curve']);link(nt,radius.outputs['Attribute'],setr.inputs['Radius'])
    profile=node(nt,'GeometryNodeCurvePrimitiveCircle');profile.inputs['Resolution'].default_value=5;profile.inputs['Radius'].default_value=1.0
    tube=node(nt,'GeometryNodeCurveToMesh');link(nt,setr.outputs['Curve'],tube.inputs['Curve']);link(nt,profile.outputs['Curve'],tube.inputs['Profile Curve'])
    mat=node(nt,'GeometryNodeSetMaterial');mat.inputs['Material'].default_value=material;link(nt,tube.outputs['Mesh'],mat.inputs['Geometry']);link(nt,mat.outputs['Geometry'],go.inputs['Geometry'])

# Phase samples are nearby poses of the SAME geometry; no image warps.
frames=list(range(1,146,12))
def animate(obj,poses):
    obj.shape_key_add(name='Basis')
    for i,coords in enumerate(poses[1:],1):
        key=obj.shape_key_add(name=f'Flow phase {i:02d}')
        key.data.foreach_set('co',np.asarray(coords,dtype=np.float32).ravel())
        for frame,value in [(frames[i-1],0),(frames[i],1)]+([(frames[i+1],0)] if i+1<len(frames) else []):
            key.value=value;key.keyframe_insert(data_path='value',frame=frame)
    # Blender 4.5 layered actions compatibility.
    action=obj.data.shape_keys.animation_data.action
    if hasattr(action,'fcurves'):
        for f in action.fcurves:
            for k in f.keyframe_points:k.interpolation='LINEAR'

report={'method':'five independent analytic twist stages, ten advection substeps each','source_assets_imported':False,'sheets':[],'frames':frames,'renders':[]}
# Distinct layers at conserved initial depth; narrow accent not a global recolor.
seeds=[
 ('Rear veil',-.61,-.12,.53,.10,'pearl',47),
 ('Upper sweep',-.30,.20,.63,.11,'pearl',83),
 ('Burgundy current',.01,-.07,.15,.13,'red',27),
 ('Lower sweep',.29,-.18,.59,-.10,'pearl',81),
 ('Front veil',.60,.07,.45,.06,'pearl',43),
]
for name,z,center,width,slope,tag,m in seeds:
    n=181
    p,u,v=seed_sheet(z,center,width,slope,n,m)
    phaseposes=[advect(p,2*np.pi*(f-1)/144) for f in frames]
    # Edge-brightness and along-strand taper, varied across the sheet.
    intensity=(.17+.83*np.maximum(0,1-u*u)**.52)*(.35+.65*np.abs(v)**3)
    intensity*=.84+.16*np.cos(4.5*u+3.1*v)
    edge=[(j*n+i,j*n+i+1) for j in range(m) for i in range(n-1)]
    faces=[(j*n+i,j*n+i+1,(j+1)*n+i+1,(j+1)*n+i) for j in range(m-1) for i in range(n-1)]
    veil=make_mesh(name+' / veil',phaseposes[0],[],faces,{'intensity':intensity},materials[tag][0])
    # Thin lines on the surface, slight radial inset avoids coincident shading.
    strandposes=[q*.9992 for q in phaseposes]
    rad=(.00030+.00033*np.abs(v)**3)*(.32+.68*np.maximum(0,1-u*u)**.45)
    if tag=='red':rad*=1.3
    fiber=make_mesh(name+' / strands',strandposes[0],edge,[],{'intensity':intensity,'fiber_radius':rad})
    filament_nodes(fiber,materials[tag][1])
    animate(veil,phaseposes);animate(fiber,strandposes)
    displacement=float(np.max(np.linalg.norm(phaseposes[3]-phaseposes[0],axis=1)))
    assert displacement>.005
    assert np.max(np.abs(phaseposes[0]-phaseposes[-1]))<1e-8
    # Length / degeneracy tests for mesh edges and faces.
    ee=np.asarray(edge); lengths=np.linalg.norm(phaseposes[0][ee[:,0]]-phaseposes[0][ee[:,1]],axis=1)
    assert np.min(lengths)>1e-7
    report['sheets'].append({'name':name,'fibers':m,'samples_per_fiber':n,'max_displacement':displacement,'max_radius':float(np.max(np.linalg.norm(phaseposes[0],axis=1))),'min_edge':float(np.min(lengths))})
# Reflective thin optical envelope, intentionally not a solid refractive ball.
bpy.ops.mesh.primitive_uv_sphere_add(segments=128,ring_count=96,radius=1.015)
shell=bpy.context.object;shell.name='Orbis / thin reflective optical envelope'
for poly in shell.data.polygons:poly.use_smooth=True
m,nt,out=mat_nodes('Optical envelope / Fresnel reflection')
trans=node(nt,'ShaderNodeBsdfTransparent')
gloss=node(nt,'ShaderNodeBsdfGlossy');gloss.inputs['Color'].default_value=(.94,.88,.82,1);gloss.inputs['Roughness'].default_value=.13
fres=node(nt,'ShaderNodeFresnel');fres.inputs['IOR'].default_value=1.32
mix(nt,out,calc(nt,'MULTIPLY',fres.outputs[0],.78),trans.outputs[0],gloss.outputs[0])
shell.data.materials.append(m)
# Studio rather than global glow: asymmetric softboxes and a floor.
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-1.23))
floor=bpy.context.object;floor.name='Studio floor'
floor_mat=bpy.data.materials.new('Studio / floor');floor_mat.use_nodes=True;floor.data.materials.append(floor_mat)
floor_bsdf=floor_mat.node_tree.nodes.get('Principled BSDF');floor_bsdf.inputs['Roughness'].default_value=.28
def aim(obj,target=(0,0,0)):obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
def area(name,loc,energy,size,size_y,color):
    d=bpy.data.lights.new(name,'AREA');d.energy=energy;d.shape='RECTANGLE';d.size=size;d.size_y=size_y;d.color=color
    o=bpy.data.objects.new(name,d);scene.collection.objects.link(o);o.location=loc;aim(o);return d
key=area('Key / upper left',(-3,-2,4),400,3,1.3,(1,.87,.74))
rim=area('Rim / lower right',(2.5,1.4,-.25),240,2.5,.5,(1,.82,.68))
fill=area('Fill / rear',(0,3,3),140,2,2,(.85,.88,1))
bpy.ops.object.camera_add(location=(0,-6,.12))
cam=bpy.context.object;cam.data.type='ORTHO';cam.data.ortho_scale=2.65;scene.camera=cam;aim(cam,(0,0,-.08))
scene.use_nodes=True;nt=scene.node_tree;nt.nodes.clear()
rl=node(nt,'CompositorNodeRLayers');glow=node(nt,'CompositorNodeGlare');glow.glare_type='FOG_GLOW';glow.quality='HIGH'
comp=node(nt,'CompositorNodeComposite');link(nt,rl.outputs['Image'],glow.inputs['Image']);link(nt,glow.outputs['Image'],comp.inputs['Image'])
def theme(light):
    floor_bsdf.inputs['Base Color'].default_value=(.68,.64,.59,1) if light else (.028,.023,.023,1)
    world.inputs['Color'].default_value=(.56,.54,.51,1) if light else (.055,.046,.048,1)
    key.energy=400 if light else 280
    rim.energy=240 if light else 190
    fill.energy=140 if light else 100
    scene.view_settings.exposure=-.25 if light else .05
def render(name,light,frame,angle,with_shell=True):
    theme(light);scene.frame_set(frame)
    cam.location=(6*math.sin(angle),-6*math.cos(angle),.12);aim(cam,(0,0,-.08))
    shell.hide_render=not with_shell
    scene.render.filepath=str(OUT/(name+'.png'))
    bpy.ops.render.render(write_still=True)
    file=Path(scene.render.filepath);assert file.stat().st_size>10000
    report['renders'].append({'name':name,'theme':'light' if light else 'dark','frame':frame,'angle':angle,'shell':with_shell,'bytes':file.stat().st_size})
    (OUT/'report.json').write_text(json.dumps(report,indent=2))
    print('ORBIS_REPORT',json.dumps(report),flush=True)
theme(False);scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'orbis_advected_filaments.blend'))
# Test evaluated output at two actual animation frames before rendering.
for frame in (1,37):
    scene.frame_set(frame);deps=bpy.context.evaluated_depsgraph_get()
    data=[]
    for obj in [o for o in scene.objects if o.name.endswith('/ strands')]:
        ev=obj.evaluated_get(deps);mesh=ev.to_mesh()
        try:
            coords=np.empty(len(mesh.vertices)*3,dtype=np.float32);mesh.vertices.foreach_get('co',coords)
            assert len(mesh.vertices)>1000 and np.isfinite(coords).all()
            data.append({'name':obj.name,'vertices':len(mesh.vertices),'hash':hashlib.sha256(coords.tobytes()).hexdigest()})
        finally:ev.to_mesh_clear()
    report.setdefault('evaluated',[]).append({'frame':frame,'objects':data})
assert all(a['hash']!=b['hash'] for a,b in zip(report['evaluated'][0]['objects'],report['evaluated'][1]['objects']))
(OUT/'report.json').write_text(json.dumps(report,indent=2))
render('01_structure_only',False,1,0,False)
render('02_dark',False,1,0)
render('03_light',True,1,0)
render('04_side_motion',False,37,math.radians(35))
