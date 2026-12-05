"""Workspace-owned, fixed-command LIVE Blender bridge.

Run this module inside Blender, then call start(PROJECT_ROOT). The HTTP thread
never touches bpy: fixed commands enter a queue drained by an app timer on
Blender's main thread. It exposes no eval/exec, shell or arbitrary-path API.
"""
from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import builtins
import hashlib
import json
import math
import os
import queue
import re
import secrets
import threading
import time
import bpy
from mathutils import Vector

SCENE_PREFIX='Gaoligong Vegetation Atlas'
COLLECTION_PREFIX='GV_ATLAS'
ALLOWED={'state','apply','transform','capture'}


def _sha(data): return hashlib.sha256(data).hexdigest()
def _file_sha(path): return _sha(Path(path).read_bytes())
def runtime_path(root):
    root=Path(root).resolve()
    return root/'.runtime/live_blender'/(_sha(str(root).encode())[:16]+'.json')
def _relative(root,path,must_exist=True):
    result=(root/str(path)).resolve(strict=must_exist)
    if not result.is_relative_to(root): raise ValueError('Path escapes this project.')
    return result

def _mesh_data(ob,depsgraph):
    """Capture current edit-mode vertices, or evaluated object-mode modifiers."""
    if ob.mode=='EDIT':
        import bmesh
        bm=bmesh.from_edit_mesh(ob.data);bm.verts.ensure_lookup_table();bm.verts.index_update()
        verts=[list(ob.matrix_world@v.co) for v in bm.verts]
        faces=[[v.index for v in face.verts] for face in bm.faces]
        source='current edit mesh (base topology)'
    else:
        evaluated=ob.evaluated_get(depsgraph);mesh=evaluated.to_mesh()
        try:
            verts=[list(ob.matrix_world@v.co) for v in mesh.vertices]
            faces=[list(p.vertices) for p in mesh.polygons]
        finally: evaluated.to_mesh_clear()
        source='evaluated mesh including modifiers'
    return {'vertices':verts,'faces':faces,'capture_source':source}


class LiveBridge:
    def __init__(self,root,port):
        self.root=Path(root).resolve(strict=True);self.port=int(port);self.blender_version=bpy.app.version_string
        if not (self.root/'scripts').is_dir(): raise ValueError('Project scripts folder is missing.')
        self.token=secrets.token_urlsafe(32);self.pending=queue.Queue();self.scene_name=None;self.collection_name=None
        self.active_run=None;self.active_manifest=None;self.last_capture=None;self.last_fingerprint=None;self.running=True
        bridge=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def _reply(self,status,value):
                encoded=json.dumps(value,allow_nan=False).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(encoded)));self.end_headers();self.wfile.write(encoded)
            def _auth(self):
                # Browser pages cannot use this bridge, even if served on localhost.
                if self.headers.get('Origin') or self.headers.get('Authorization')!='Bearer '+bridge.token:
                    self._reply(403,{'status':'error','error':'Authenticated local client required.'});return False
                return True
            def do_GET(self):
                if not self._auth(): return
                if self.path=='/health':
                    self._reply(200,{'status':'connected','project_root':str(bridge.root),'blender_version':bridge.blender_version,'pid':os.getpid(),'transport':'local fixed-command bridge + main-thread timer'});return
                if self.path!='/state': self._reply(404,{'status':'error','error':'Unknown endpoint.'});return
                self._queue('state',{})
            def do_POST(self):
                if not self._auth(): return
                command=self.path.lstrip('/')
                if command not in ALLOWED: self._reply(404,{'status':'error','error':'Unknown command.'});return
                try:
                    length=int(self.headers.get('Content-Length','0'))
                    if not 0<length<=8192: raise ValueError('Invalid request size.')
                    args=json.loads(self.rfile.read(length))
                    if not isinstance(args,dict): raise ValueError('Object arguments required.')
                except Exception as exc: self._reply(400,{'status':'error','error':str(exc)});return
                self._queue(command,args)
            def _queue(self,command,args):
                ticket={'command':command,'args':args,'done':threading.Event()};bridge.pending.put(ticket)
                if not ticket['done'].wait(240): self._reply(504,{'status':'error','error':'Blender is busy; finish the current modal operation and try again.'});return
                self._reply(200 if ticket.get('ok') else 400,ticket['result'])
        self.server=ThreadingHTTPServer(('127.0.0.1',self.port),Handler)
        self.port=self.server.server_address[1]
        self.server.daemon_threads=True
        self.thread=threading.Thread(target=self.server.serve_forever,name='LandscapeLensLocalBridge',daemon=True);self.thread.start()
        self.timer=self.pump;bpy.app.timers.register(self.timer,first_interval=.05,persistent=True)
        path=runtime_path(self.root);path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps({'endpoint':f'http://127.0.0.1:{self.port}','token':self.token,'project_root':str(self.root),'pid':os.getpid(),'started_at_utc':datetime.now(timezone.utc).isoformat()},indent=2));os.chmod(path,0o600)

    def pump(self):
        if not self.running: return None
        try: ticket=self.pending.get_nowait()
        except queue.Empty: return .05
        try:
            command=ticket['command'];args=ticket['args']
            if command=='state': result=self.state()
            elif command=='apply': result=self.apply(**args)
            elif command=='transform': result=self.transform(**args)
            elif command=='capture': result=self.capture(**args)
            else: raise ValueError('Unsupported command.')
            ticket.update(ok=True,result=result)
        except Exception as exc:
            ticket.update(ok=False,result={'status':'error','error':type(exc).__name__+': '+str(exc)})
        finally: ticket['done'].set()
        return .05

    def stop(self):
        self.running=False
        if bpy.app.timers.is_registered(self.timer): bpy.app.timers.unregister(self.timer)
        self.server.shutdown();self.server.server_close()
        path=runtime_path(self.root)
        if path.exists(): path.unlink()

    def _scene(self,required=False):
        scene=bpy.data.scenes.get(self.scene_name) if self.scene_name else None
        if scene and scene.get('ll_project_root')!=str(self.root): raise ValueError('Scene ownership marker changed.')
        if required and scene is None: raise ValueError('No project run is applied. Generate or apply a run first.')
        return scene

    def _objects(self):
        self._scene(True)
        collection=bpy.data.collections.get(self.collection_name)
        if not collection or collection.get('ll_project_root')!=str(self.root): raise ValueError('Project collection is missing.')
        return [o for o in collection.all_objects if o.type=='MESH' and o.get('ll_role')=='surface']

    def _snapshot(self):
        scene=self._scene(True)
        bpy.context.view_layer.update()
        graph=bpy.context.evaluated_depsgraph_get();objects=[];raw=[]
        for ob in sorted(self._objects(),key=lambda x:x.name):
            mesh=_mesh_data(ob,graph)
            hash_value=_sha(json.dumps(mesh,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
            item={'name':ob.name,'type':ob.type,'location':list(ob.location),'rotation_euler':list(ob.rotation_euler),'scale':list(ob.scale),'vertices':len(mesh['vertices']),'polygons':len(mesh['faces']),'fingerprint':hash_value,'capture_source':mesh['capture_source'],'parent_id':ob.get('ll_parent_id'),'mode':ob.mode}
            objects.append(item);raw.append({'object':item,**mesh})
        fingerprint=_sha(json.dumps(objects,sort_keys=True,separators=(',',':')).encode())
        return fingerprint,objects,raw

    def state(self):
        scene=self._scene()
        default={'status':'connected','scene_name':self.scene_name,'run_id':self.active_run,'selection':self.active_manifest.get('selection',{}) if self.active_manifest else {},'project_collection':self.collection_name,'last_capture_version_id':self.last_capture,'blender_version':bpy.app.version_string,'open_blend_filepath':bpy.data.filepath,'all_scene_names':[s.name for s in bpy.data.scenes]}
        if scene is None: return {**default,'fingerprint':None,'objects':[],'changed_since_capture':False,'message':'Connected; no project geometry has been applied.'}
        fingerprint,objects,_=self._snapshot()
        return {**default,'fingerprint':fingerprint,'objects':objects,'changed_since_capture':self.last_fingerprint is None or fingerprint!=self.last_fingerprint}

    def apply(self,run_id):
        if not isinstance(run_id,str) or not re.fullmatch('[a-f0-9]{16}',run_id): raise ValueError('Expected a generated 16-character run ID.')
        out=_relative(self.root,'derived/runs/'+run_id)
        manifest=json.loads((out/'manifest.json').read_text())
        obj=_relative(self.root,manifest['outputs']['obj'])
        if _file_sha(obj)!=manifest['output_sha256']['obj']: raise ValueError('Generated mesh hash mismatch.')
        scene=self._scene()
        if scene is None:
            scene=bpy.data.scenes.new(SCENE_PREFIX)
            scene['ll_project_root']=str(self.root);self.scene_name=scene.name
            scene.world=bpy.data.worlds.new('LL Interactive world');scene.world.color=(.12,.15,.18)
        # Keep earlier project runs intact; only hide owned collections.
        for collection in scene.collection.children:
            if collection.get('ll_project_root')==str(self.root): collection.hide_viewport=True;collection.hide_render=True
        collection=bpy.data.collections.new(COLLECTION_PREFIX+'_'+run_id)
        collection['ll_project_root']=str(self.root);collection['ll_run_id']=run_id;scene.collection.children.link(collection)
        self.collection_name=collection.name
        windows=list(bpy.context.window_manager.windows)
        if not windows: raise RuntimeError('A running interactive Blender window is required.')
        windows[0].scene=scene
        before=set(bpy.data.objects)
        with bpy.context.temp_override(window=windows[0],scene=scene,view_layer=scene.view_layers[0]):
            bpy.ops.wm.obj_import(filepath=str(obj),forward_axis='Y',up_axis='Z')
        created=[o for o in bpy.data.objects if o not in before]
        meshes=[o for o in created if o.type=='MESH']
        for ob in created:
            for parent in list(ob.users_collection): parent.objects.unlink(ob)
            collection.objects.link(ob)
            ob['ll_project_root']=str(self.root);ob['ll_role']='surface'
            candidate=next((r['parent_id'] for r in manifest.get('records',[]) if re.sub('[^a-zA-Z0-9_]','_',r['parent_id'])==ob.name.split('.')[0]),None)
            ob['ll_parent_id']=candidate or ob.name
            if ob.type=='MESH':
                for face in ob.data.polygons: face.use_smooth=True
        if not meshes: raise ValueError('Generated OBJ contained no meshes.')
        self.active_run=run_id;self.active_manifest=manifest;self.last_capture=None;self.last_fingerprint=None
        for ob in scene.objects: ob.select_set(False)
        for ob in meshes: ob.select_set(True)
        scene.view_layers[0].objects.active=meshes[0]
        bounds=[ob.matrix_world@Vector(p) for ob in meshes for p in ob.bound_box]
        center=Vector(tuple((min(p[i] for p in bounds)+max(p[i] for p in bounds))/2 for i in range(3)))
        span=max(max(p[i] for p in bounds)-min(p[i] for p in bounds) for i in range(3))
        for window in windows:
            if window.scene!=scene: continue
            for area in window.screen.areas:
                if area.type=='VIEW_3D':
                    space=area.spaces.active;space.region_3d.view_location=center;space.region_3d.view_distance=max(span*1.5,8);space.shading.type='SOLID';space.shading.color_type='MATERIAL'
        result=self.state();result['action']='applied_live';return result

    def transform(self,object_name,location_delta=None,scale_factor=1.,rotation_z=0.):
        found={o.name:o for o in self._objects()}
        if object_name not in found: raise ValueError('Object is not an active project surface.')
        ob=found[object_name]
        if ob.mode!='OBJECT': raise ValueError('Finish Edit Mode before applying object transforms; capture can read Edit Mode.')
        delta=[0.,0.,0.] if location_delta is None else list(location_delta)
        if len(delta)!=3 or any(not math.isfinite(float(x)) or abs(float(x))>20 for x in delta): raise ValueError('location_delta needs three finite values within ±20.')
        if not math.isfinite(float(scale_factor)) or not .25<=float(scale_factor)<=4: raise ValueError('scale_factor must be 0.25–4.')
        if not math.isfinite(float(rotation_z)) or abs(float(rotation_z))>180: raise ValueError('rotation_z must be within ±180 degrees.')
        proposed=[float(x)*float(scale_factor) for x in ob.scale]
        if min(abs(x) for x in proposed)<.05 or max(abs(x) for x in proposed)>20: raise ValueError('Resulting object scale is outside 0.05–20.')
        before=self.state()['fingerprint'];ob.location+=Vector(tuple(float(x) for x in delta));ob.scale=proposed;ob.rotation_euler.z+=math.radians(float(rotation_z));bpy.context.view_layer.update()
        result=self.state();result.update({'action':'transformed_live','previous_fingerprint':before,'transform_arguments':{'object_name':object_name,'location_delta':delta,'scale_factor':float(scale_factor),'rotation_z_degrees':float(rotation_z)}});return result

    def _parents(self):
        original=self.active_manifest.get('selection',{})
        parents=list(original.get('image_ids',[]))+list(original.get('text_ids',[]))+['plot_'+p for p in original.get('plot_ids',[])]
        registry=self.root/'results/derived_catalogue.json'
        if registry.exists():
            records=json.loads(registry.read_text());available={r['id'] for r in records}
            candidate='derived_'+str(self.last_capture or self.active_run)+'_model'
            if candidate in available: return [candidate]
        return parents

    def _contours(self,raw,line_count):
        all_vertices=[v for item in raw for v in item['vertices']]
        if not all_vertices: raise ValueError('There are no vertices to capture.')
        low=[min(v[i] for v in all_vertices) for i in range(3)];high=[max(v[i] for v in all_vertices) for i in range(3)]
        span_z=high[2]-low[2];levels=[low[2]+span_z*(i+1)/(line_count+1) for i in range(line_count)]
        segments=[]
        for item in raw:
            vertices=item['vertices']
            for face in item['faces']:
                polygon=[vertices[i] for i in face]
                for z in levels:
                    cross=[]
                    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
                        if (a[2]<=z<b[2]) or (b[2]<=z<a[2]):
                            t=(z-a[2])/(b[2]-a[2]);cross.append([a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1]),z])
                    for i in range(0,len(cross)-1,2): segments.append([cross[i],cross[i+1]])
        return segments,low,high

    def _render(self,scene,out,raw,segments,low,high):
        # Render helpers belong only to this project's dedicated scene.
        helpers=bpy.data.collections.get('LL Capture Helpers')
        if helpers is None or helpers.get('ll_project_root')!=str(self.root):
            helpers=bpy.data.collections.new('LL Capture Helpers');helpers['ll_project_root']=str(self.root);scene.collection.children.link(helpers)
        helpers.hide_render=False;helpers.hide_viewport=False
        def new_object(name,data):
            ob=bpy.data.objects.new(name,data);helpers.objects.link(ob);ob['ll_role']='capture_helper';return ob
        def mat(name,rgba):
            m=bpy.data.materials.new(name);m.diffuse_color=rgba;m.use_nodes=True;m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value=rgba;m.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value=.8;return m
        center=Vector(tuple((a+b)/2 for a,b in zip(low,high)));span=max(high[i]-low[i] for i in range(3));span=max(span,1)
        camera_data=bpy.data.cameras.new('LL Capture Camera');camera=new_object('LL Capture Camera',camera_data);camera_data.type='ORTHO';camera_data.ortho_scale=span*1.55;camera.location=center+Vector((span*.65,-span*.9,span*1.05));camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler()
        old_camera=scene.camera;scene.camera=camera
        lights=[]
        for name,offset,energy in [('LL Key',(.4,-.5,1.5),1100),('LL Fill',(-.7,.5,.9),600)]:
            data=bpy.data.lights.new(name,'AREA');data.energy=energy*span*span/25;data.shape='DISK';data.size=span*.9;ob=new_object(name,data);ob.location=center+Vector(offset)*span;ob.rotation_euler=(center-ob.location).to_track_quat('-Z','Y').to_euler();lights.append(ob)
        sun_data=bpy.data.lights.new('LL Sun','SUN');sun_data.energy=3.5
        sun=new_object('LL Sun',sun_data);sun.rotation_euler=(.35,-.5,-.3);lights.append(sun)
        world=scene.world
        if world is None: world=bpy.data.worlds.new('LL Capture world');scene.world=world
        world.use_nodes=True;world.node_tree.nodes['Background'].inputs['Color'].default_value=(.38,.44,.48,1);world.node_tree.nodes['Background'].inputs['Strength'].default_value=.8
        scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=16;scene.cycles.use_denoising=True;scene.render.resolution_x=1200;scene.render.resolution_y=900;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.render.film_transparent=False;scene.render.filepath=str(out/'render.png');scene.view_settings.view_transform='AgX';scene.view_settings.exposure=-.5
        try:
            bpy.ops.render.render(write_still=True,scene=scene.name)
            # A separate minimal scene renders freshly extracted edited-mesh contours.
            drawing=bpy.data.scenes.new('LL temporary contour capture');drawing.world=bpy.data.worlds.new('LL drawing white');drawing.world.use_nodes=True;drawing.world.node_tree.nodes['Background'].inputs['Color'].default_value=(1,1,1,1);drawing.world.node_tree.nodes['Background'].inputs['Strength'].default_value=1
            curve=bpy.data.curves.new('LL captured contour segments','CURVE');curve.dimensions='3D';curve.bevel_depth=max(span*.0007,.002);curve.bevel_resolution=0
            for a,b in segments:
                spline=curve.splines.new('POLY');spline.points.add(1);spline.points[0].co=(a[0],a[1],0,1);spline.points[1].co=(b[0],b[1],0,1)
            strokes=bpy.data.objects.new('Captured mesh contours',curve);drawing.collection.objects.link(strokes)
            ink=bpy.data.materials.new('LL contour emission');ink.use_nodes=True;nodes=ink.node_tree.nodes;nodes.clear();emission=nodes.new('ShaderNodeEmission');emission.inputs['Color'].default_value=(.015,.09,.11,1);output=nodes.new('ShaderNodeOutputMaterial');ink.node_tree.links.new(emission.outputs[0],output.inputs[0]);curve.materials.append(ink)
            cd=bpy.data.cameras.new('LL drawing camera');co=bpy.data.objects.new('LL drawing camera',cd);drawing.collection.objects.link(co);co.location=(center.x,center.y,span*2);co.rotation_euler=(0,0,0);cd.type='ORTHO';cd.ortho_scale=max(high[0]-low[0],(high[1]-low[1])*4/3)*1.12;drawing.camera=co
            drawing.render.engine='CYCLES';drawing.cycles.samples=1;drawing.render.resolution_x=1200;drawing.render.resolution_y=900;drawing.render.resolution_percentage=100;drawing.render.image_settings.file_format='PNG';drawing.render.filepath=str(out/'drawing_only.png');drawing.view_settings.view_transform='Standard'
            bpy.ops.render.render(write_still=True,scene=drawing.name)
        finally:
            scene.camera=old_camera or camera
            # Delete only our temporary drawing scene; no user scene is touched.
            if 'drawing' in locals():
                for ob in list(drawing.objects): bpy.data.objects.remove(ob,do_unlink=True)
                bpy.data.scenes.remove(drawing)
            for ob in lights: bpy.data.objects.remove(ob,do_unlink=True)
            if old_camera is not None: bpy.data.objects.remove(camera,do_unlink=True)

    def capture(self,label='live_edit'):
        if not isinstance(label,str) or len(label)>80: raise ValueError('label must be at most 80 characters.')
        scene=self._scene(True);before,objects,raw=self._snapshot();parents=self._parents()
        version_id='live_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'_'+before[:8]
        out=_relative(self.root,'derived/live_versions/'+version_id,must_exist=False);out.mkdir(parents=True,exist_ok=False)
        obj_lines=['# Captured LIVE Blender geometry in world coordinates'];offset=0
        for item in raw:
            obj_lines.append('o '+re.sub('[^a-zA-Z0-9_]','_',item['object']['name']))
            obj_lines.extend('v '+' '.join(f'{x:.9g}' for x in v) for v in item['vertices'])
            obj_lines.extend('f '+' '.join(str(i+offset+1) for i in face) for face in item['faces']);offset+=len(item['vertices'])
        (out/'terrain.obj').write_text('\n'.join(obj_lines)+'\n')
        line_count=int(self.active_manifest.get('parameters',{}).get('line_count',14));segments,low,high=self._contours(raw,line_count)
        width=max(high[0]-low[0],1e-6);height=max(high[1]-low[1],1e-6);pad=max(width,height)*.04
        svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{low[0]-pad} {-high[1]-pad} {width+2*pad} {height+2*pad}">','<title>Contours extracted from captured LIVE Blender meshes</title>','<g fill="none" stroke="#145b65" stroke-width="'+str(max(width,height)*.001)+'">']
        svg.extend(f'<path d="M {a[0]:.6f},{-a[1]:.6f} L {b[0]:.6f},{-b[1]:.6f}"/>' for a,b in segments);svg.extend(['</g>','</svg>']);(out/'drawing.svg').write_text('\n'.join(svg))
        self._render(scene,out,raw,segments,low,high)
        # A library write includes this scene's linked objects and dependencies;
        # it leaves the currently opened .blend path and unrelated scenes intact.
        old_filepath=bpy.data.filepath
        bpy.data.libraries.write(str(out/'landscape.blend'),{scene},path_remap='RELATIVE',fake_user=True,compress=True)
        after=self._snapshot()[0]
        outputs={'render':str((out/'render.png').relative_to(self.root)),'obj':str((out/'terrain.obj').relative_to(self.root)),'blend':str((out/'landscape.blend').relative_to(self.root)),'drawing_svg':str((out/'drawing.svg').relative_to(self.root)),'drawing_png':str((out/'drawing_only.png').relative_to(self.root)),'drawing_only_png':str((out/'drawing_only.png').relative_to(self.root)),'manifest':str((out/'manifest.json').relative_to(self.root))}
        receipt={'status':'completed','live':True,'run_id':version_id,'version_id':version_id,'parent_run_id':self.active_run,'parent_ids':parents,'run_dir':str(out.relative_to(self.root)),'selection':self.active_manifest.get('selection',{}),'parameters':self.active_manifest.get('parameters',{}),'label':label,'scene_name':scene.name,'project_collection':self.collection_name,'scene_fingerprint':before,'source_fingerprint':self.last_fingerprint or before,'fingerprint_before_capture':before,'fingerprint_after_capture':after,'changed_since_previous_capture':self.last_fingerprint is not None and before!=self.last_fingerprint,'objects':objects,'outputs':outputs,'geometry':{'surface_objects':len(objects),'surface_vertices':sum(x['vertices'] for x in objects),'surface_polygons':sum(x['polygons'] for x in objects)},'blender_version':bpy.app.version_string,'created_at_utc':datetime.now(timezone.utc).isoformat(),'interpretation':'Captured current LIVE Blender mesh geometry, including object transforms and available evaluated modifiers. Contours are newly intersected from these captured meshes.','open_blend_filepath_unchanged':bpy.data.filepath==old_filepath,'transport':'MCP stdio → authenticated localhost bridge → Blender main-thread timer'}
        receipt['design_intent']=self.active_manifest.get('design_intent',{})
        receipt['vegetation_design']=self.active_manifest.get('vegetation_design',{})
        receipt['input_lineage']=self.active_manifest.get('input_lineage',[])
        receipt['initial_design_measurements']=self.active_manifest.get('measurements',{})
        receipt['measurement_note']='Initial design measurements describe the generating field. Current edited geometry is measured separately from the captured OBJ during catalogue registration.'
        receipt['output_sha256']={key:_file_sha(self.root/path) for key,path in outputs.items() if key!='manifest'}
        (out/'manifest.json').write_text(json.dumps(receipt,indent=2));(out/'receipt.json').write_text(json.dumps(receipt,indent=2))
        self.last_capture=version_id;self.last_fingerprint=after
        return receipt


def start(project_root,port=9879):
    """Start from Blender's console or its existing authenticated MCP tool."""
    existing=getattr(builtins,'_GAOLIGONG_ATLAS_LIVE_BRIDGE',None)
    root=Path(project_root).resolve(strict=True)
    if existing:
        if existing.root==root and existing.running: return {'status':'connected','endpoint':f'http://127.0.0.1:{existing.port}','scene_name':existing.scene_name}
        existing.stop()
    bridge=LiveBridge(root,port);builtins._GAOLIGONG_ATLAS_LIVE_BRIDGE=bridge
    return {'status':'connected','endpoint':f'http://127.0.0.1:{bridge.port}','project_root':str(root),'scene_name':None}


def stop():
    bridge=getattr(builtins,'_GAOLIGONG_ATLAS_LIVE_BRIDGE',None)
    if bridge: bridge.stop();delattr(builtins,'_GAOLIGONG_ATLAS_LIVE_BRIDGE')
