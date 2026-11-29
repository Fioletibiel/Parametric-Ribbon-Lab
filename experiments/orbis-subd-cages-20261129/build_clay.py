"""Orbis vNext / editable closed-around-the-back SubD cages.
The 240 independently authored vertices were tested locally in a separate
Catmull-Clark renderer. No reference image is included. This is a clay
diagnostic, not an accepted avatar. No animation or deployment.
"""
import base64,zlib,json,math,sys
from pathlib import Path
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
RAW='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'
CAGES=json.loads(zlib.decompress(base64.b64decode(RAW)))
# Collision-guided depth corrections preserving projected x/z coordinates.
for index,item in enumerate(CAGES):
    for k,(x,y,z) in enumerate(item['verts']):
        station=k//5
        front=1 if station<7 else .6 if station in (7,11) else 0
        delta=.45*front if index==0 else -.4*(1-front) if index==2 else -.23*front if index==3 else 0
        y+=delta*math.sqrt(max(0,1-x*x-z*z))
        assert x*x+y*y+z*z<1
        item['verts'][k]=[x,y,z]

args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
OUT=Path(args[0] if args else 'out').resolve()
OUT.mkdir(parents=True,exist_ok=True)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=32
scene.cycles.use_denoising=False
for layer in scene.view_layers:
    if hasattr(layer.cycles,'use_denoising'):layer.cycles.use_denoising=False
scene.render.resolution_x=720
scene.render.resolution_y=720
scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGB'
scene.world.use_nodes=True
scene.world.node_tree.nodes.get('Background').inputs[0].default_value=(.045,.038,.043,1)
scene.world.node_tree.nodes.get('Background').inputs[1].default_value=.6
colors=[(.42,.37,.35),(.71,.64,.56),(.31,.28,.29),(.61,.55,.49)]
objects=[]
for index,item in enumerate(CAGES):
    verts=item['verts']
    assert len(verts)==60 and max(Vector(p).length for p in verts)<1
    faces=[]
    for i in range(12):
        for j in range(4):
            a=i*5+j;b=((i+1)%12)*5+j
            faces.append((a,b,b+1,a+1))
    item['faces']=faces
    mesh=bpy.data.meshes.new(item['name']+' / direct control cage')
    mesh.from_pydata(verts,[],faces);mesh.update()
    assert not mesh.validate(verbose=True)
    obj=bpy.data.objects.new(item['name'],mesh)
    bpy.context.collection.objects.link(obj)
    uv=mesh.uv_layers.new(name='SurfaceUV')
    for p in mesh.polygons:
        p.use_smooth=True
        for loop_index in p.loop_indices:
            i,j=divmod(mesh.loops[loop_index].vertex_index,5)
            u=i/12
            if p.index//4==11 and i==0:u=1
            uv.data[loop_index].uv=(u,j/4)
    mod=obj.modifiers.new('Catmull-Clark / editable surface','SUBSURF')
    mod.levels=3;mod.render_levels=4
    mat=bpy.data.materials.new('Clay / '+item['name'])
    mat.use_nodes=True
    p=mat.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value=(*colors[index],1)
    p.inputs['Roughness'].default_value=.52
    obj.data.materials.append(mat)
    objects.append(obj)
# Glass boundary is an actual guide only, never included in the clay render.
bpy.ops.mesh.primitive_uv_sphere_add(radius=1,segments=64,ring_count=32)
guide=bpy.context.object;guide.name='Optical envelope / construction guide'
guide.display_type='WIRE';guide.hide_render=True
guide.hide_set(True)
# Geometry QA: count candidate overlapping triangle pairs on evaluated meshes.
# BVH overlap is a diagnostic, not proof of a physically correct fold.
bpy.context.view_layer.update()
deps=bpy.context.evaluated_depsgraph_get()
trees=[BVHTree.FromObject(o,deps) for o in objects]
stats={'source_vertices':sum(len(o.data.vertices) for o in objects),
       'source_quads':sum(len(o.data.polygons) for o in objects),
       'surfaces':len(objects),'max_radius':max(Vector(v).length for c in CAGES for v in c['verts']),
       'pair_overlap_candidates':[]}
for i in range(len(trees)):
    for j in range(i+1,len(trees)):
        stats['pair_overlap_candidates'].append({'a':objects[i].name,'b':objects[j].name,'count':len(trees[i].overlap(trees[j]))})
(OUT/'cages.json').write_text(json.dumps(CAGES,indent=2))
(OUT/'geometry_qa.json').write_text(json.dumps(stats,indent=2))
print('GEOMETRY_QA',json.dumps(stats),flush=True)
def area(name,loc,energy,size):
    data=bpy.data.lights.new(name,'AREA');data.energy=energy;data.size=size
    ob=bpy.data.objects.new(name,data);bpy.context.collection.objects.link(ob)
    ob.location=loc;ob.rotation_euler=(-ob.location).to_track_quat('-Z','Y').to_euler()
area('Clay key',(-3,-4,4),220,4)
area('Clay fill',(4,-2,1),90,3)
area('Clay rear',(1,3,3),130,3)
camdata=bpy.data.cameras.new('Form inspection')
cam=bpy.data.objects.new('Form inspection',camdata)
bpy.context.collection.objects.link(cam);scene.camera=cam
camdata.type='ORTHO';camdata.ortho_scale=2.2
def camera(a):
    t=math.radians(a);cam.location=(4*math.sin(t),-4*math.cos(t),0)
    cam.rotation_euler=(-cam.location).to_track_quat('-Z','Y').to_euler()
camera(0)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'orbis_subd_cages.blend'))
for name,a in [('front',0),('threequarter',35),('side',90)]:
    camera(a);scene.render.filepath=str(OUT/(name+'.png'))
    bpy.ops.render.render(write_still=True)
print('COMPLETE: editable cages and three neutral camera renders',flush=True)
