"""Audit an author-published Blender tutorial scene in place.
No third-party scene or rendered frames are distributed. This is a source
reproduction and evaluation tool, not an Orbis reconstruction."""
import bpy, sys, json, os, hashlib, math
from pathlib import Path
from collections import Counter
from array import array
args=sys.argv[sys.argv.index('--')+1:]
out=Path(args[0]).resolve();out.mkdir(parents=True,exist_ok=True)
scene=bpy.context.scene
report={'blender':bpy.app.version_string,'source':Path(bpy.data.filepath).name,
        'scene':scene.name,'original_engine':scene.render.engine,
        'frame_range':[scene.frame_start,scene.frame_end],
        'camera':scene.camera.name if scene.camera else None,'groups':[],'objects':[],'frames':[]}
for t in bpy.data.node_groups:
    if t.bl_idname!='GeometryNodeTree':continue
    report['groups'].append({'name':t.name,'nodes':len(t.nodes),'links':len(t.links),
        'types':dict(Counter(n.bl_idname for n in t.nodes)),
        'nested':[n.node_tree.name for n in t.nodes if n.type=='GROUP' and n.node_tree]})
objects=[o for o in scene.objects if any(m.type=='NODES' for m in o.modifiers)]
for o in objects:
    report['objects'].append({'name':o.name,'type':o.type,'modifiers':[{'name':m.name,'node_group':m.node_group.name if m.node_group else None} for m in o.modifiers if m.type=='NODES']})
assert objects and report['groups'], 'No actual Geometry Nodes scene found'
def save_report():
    (out/'audit.json').write_text(json.dumps(report,indent=2))
    print('AUDIT',json.dumps(report),flush=True)
save_report()
# Evaluate actual output, not merely the graph's existence. Sample at two
# frames. Vertex hash comparison does not imply visually natural motion.
for frame in sorted(set([scene.frame_start, min(scene.frame_end,scene.frame_start+24)])):
    scene.frame_set(frame)
    deps=bpy.context.evaluated_depsgraph_get()
    samples=[]
    for o in objects:
        ev=o.evaluated_get(deps)
        try:
            mesh=ev.to_mesh()
            if mesh is None:continue
            co=array('f',[0.0])*(len(mesh.vertices)*3)
            mesh.vertices.foreach_get('co',co)
            samples.append({'name':o.name,'vertices':len(mesh.vertices),'faces':len(mesh.polygons),'sha256':hashlib.sha256(co.tobytes()).hexdigest(),'finite':all(map(math.isfinite,co))})
        finally:
            ev.to_mesh_clear()
    report['frames'].append({'frame':frame,'evaluated':samples})
save_report()
# Reproduce the author's original composition, keeping the node graph,
# materials, camera and lighting. Reduce only render resolution and samples.
# Headless Eevee may not be available on CPU runners: render a separate
# Cycles diagnostic if necessary, never label it identical to the author.
if scene.camera is None:
    report['render']={'status':'no_author_camera','visual_approval':False,'public_output':False}
    save_report()
    sys.exit(0)
scene.frame_set(scene.frame_start)
scale=min(100,max(1,int(100*640/max(scene.render.resolution_x,scene.render.resolution_y))))
scene.render.resolution_percentage=scale
scene.render.image_settings.file_format='PNG'
scene.render.filepath='/tmp/entagma_reproduction.png'
engine=scene.render.engine
if engine!='CYCLES':
    scene.render.engine='CYCLES'
scene.cycles.samples=24
scene.cycles.device='CPU'
scene.cycles.use_denoising=False
for vl in scene.view_layers:
    if hasattr(vl.cycles,'use_denoising'):vl.cycles.use_denoising=False
report['render_engine']=scene.render.engine
report['engine_changed']=engine!=scene.render.engine
save_report()
bpy.ops.render.render(write_still=True)
p=Path(scene.render.filepath)
assert p.is_file() and p.stat().st_size>1000
im=bpy.data.images.load(str(p),check_existing=False)
a=array('f',[0.0])*len(im.pixels)
im.pixels.foreach_get(a)
means=[sum(a[c::4])/(len(a)//4) for c in range(3)]
stds=[math.sqrt(sum((x-means[c])**2 for x in a[c::4])/(len(a)//4)) for c in range(3)]
report['render']={'status':'completed','size':list(im.size),'bytes':p.stat().st_size,'mean_rgb':means,'std_rgb':stds,'finite':all(map(math.isfinite,a)),'visual_approval':False,'public_output':False}
save_report()
