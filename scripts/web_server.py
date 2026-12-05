"""Local independent classroom app, backed by the real catalogue and MCP tools."""
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
import asyncio, json, mimetypes, os, sys, threading, uuid, time, re

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from runtime_config import configure
configure()
from analysis import prepare_features, CLASSES
from catalogue import CatalogueSearchEngine
_,_,FEATURES,_=prepare_features(ROOT)
SOURCES=json.loads((ROOT/'results/catalogue.json').read_text())
ENGINE=CatalogueSearchEngine(ROOT,SOURCES,FEATURES)
LOCK=threading.RLock()
JOBS={}
ACTIVE=None

def records():
    return ENGINE.rows

def record(identifier):
    found=next((r for r in records() if r['id']==identifier),None)
    if found is None:raise ValueError('Unknown asset ID.')
    return found

def group(row):
    return row.get('display_group',row['modality'])

def asset(row):
    r=dict(row)
    r['group']=group(row)
    r['origin']=r.get('origin','source')
    r['preview_url']='/files/'+r['path'] if r['modality']=='image' else None
    r['source_url']=r.get('source_url','')
    if r['modality']=='text' and r['origin']=='source':r['license']='CC0 1.0 · GBIF regional checklist'
    return r

def summary():
    counts={g:sum(group(r)==g for r in records()) for g in ['image','text','drawing','model']}
    return {'project_root':str(ROOT),'counts':counts,'source_images':sum(r['modality']=='image' for r in SOURCES),'source_texts':sum(r['modality']=='text' for r in SOURCES),'generated':sum(r.get('origin')=='derived' for r in records()),'classes':CLASSES,'active_job':ACTIVE}

def start_job(action,args):
    global ACTIVE
    with LOCK:
        if ACTIVE and JOBS[ACTIVE]['status']=='running':raise ValueError('An operation is already running. Wait for it to finish.')
        identifier=uuid.uuid4().hex[:12]
        JOBS[identifier]={'id':identifier,'action':action,'status':'running','started':time.time()}
        ACTIVE=identifier
    def work():
        try:
            from workflow import translate_and_register,capture_and_register,record_event
            from mcp_client import live_read_scene,live_transform_object
            from local_agent import run_agent
            with LOCK:
                if action=='recompute':
                    from recompute_plot import run
                    result=run(ROOT,str(args.get('plot_id','')),str(args.get('layer','Woody')))
                elif action=='generate':
                    visuals=list(args.get('image_ids',[]));texts=list(args.get('text_ids',[]))
                    if not 1<=len(visuals)<=6 or len(texts)>3:raise ValueError('Select 1–6 visuals and up to 3 texts.')
                    if any(record(i)['modality']!='image' for i in visuals) or any(record(i)['modality']!='text' for i in texts):raise ValueError('Input types do not match.')
                    result=asyncio.run(translate_and_register(ROOT,ENGINE,visuals,texts,float(args.get('relief',1.5)),int(args.get('line_count',14)),float(args.get('text_influence',.6)),plot_ids=args.get('plot_ids'),metric=args.get('metric','riv'),layer=args.get('layer','Woody')))
                elif action=='read':
                    result=asyncio.run(live_read_scene(ROOT))
                elif action=='transform':
                    allowed={k:args[k] for k in ['object_name','location_delta','scale_factor','rotation_z'] if k in args}
                    result=asyncio.run(live_transform_object(ROOT,**allowed))
                    record_event(ROOT,'web_live_transform',inputs=allowed,result=result)
                elif action=='capture':
                    result=asyncio.run(capture_and_register(ROOT,ENGINE,str(args.get('label','web_edit'))[:80]))
                elif action=='agent':
                    brief=str(args.get('brief','')).strip()
                    if not brief or len(brief)>2000:raise ValueError('Enter a brief of 1–2000 characters.')
                    result=asyncio.run(run_agent(brief,ROOT,ENGINE,origin=args.get('origin','source'),plot_ids=args.get('plot_ids'),metric=args.get('metric','riv'),layer=args.get('layer','Woody')))
                else:raise ValueError('Unknown operation.')
                JOBS[identifier].update(status='completed',result=result,finished=time.time())
        except Exception as exc:
            JOBS[identifier].update(status='failed',error=str(exc),finished=time.time())
    threading.Thread(target=work,daemon=True).start()
    return {'job_id':identifier}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def respond(self,value,status=200):
        data=json.dumps(value,allow_nan=False).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
    def host_ok(self):
        return self.headers.get('Host','') in {'127.0.0.1:8896','localhost:8896'}
    def do_POST(self):
        origin=self.headers.get('Origin','')
        if not self.host_ok() or origin not in {'http://127.0.0.1:8896','http://localhost:8896'} or self.headers.get('X-Landscape-Client')!='local':
            self.respond({'error':'Local same-origin requests only.'},403);return
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=20000:raise ValueError('Invalid request size.')
            args=json.loads(self.rfile.read(size))
            action=self.path.removeprefix('/api/')
            if action not in {'generate','read','transform','capture','agent','recompute'}:raise ValueError('Unknown operation.')
            self.respond(start_job(action,args),202)
        except Exception as exc:self.respond({'error':str(exc)},400)
    def do_GET(self):
        if not self.host_ok():self.respond({'error':'Invalid local host.'},403);return
        path=urlparse(self.path);q=parse_qs(path.query)
        one=lambda key,default='':q.get(key,[default])[0]
        try:
            if path.path=='/api/health':
                from live_connection import bridge_request
                try:
                    live=bridge_request(ROOT,'health',timeout=2)
                    blender={'status':'connected','version':live.get('blender_version')}
                except Exception:
                    blender={'status':'disconnected','hint':'Open this project with Open_Vegetation_Website.command; keep Blender open.'}
                self.respond({'server':'running','blender':blender,'saved_evidence_is_live_status':False});return
            if path.path=='/api/walk':
                result=json.loads((ROOT/'results/botanical_walk.json').read_text());refs={}
                for row in SOURCES:
                    if row['modality'] not in {'image','text'} or not row.get('species'):continue
                    bucket=refs.setdefault(row['species'],{'photos':[],'texts':[]})
                    if row['modality']=='image' and len(bucket['photos'])<6:bucket['photos'].append({'id':row['id'],'path':row['path'],'creator':row.get('creator'),'license':row.get('license'),'source_url':row.get('source_url'),'family':row.get('family')})
                    elif row['modality']=='text':bucket['texts'].append({'id':row['id'],'family':row.get('family'),'source_url':row.get('source_url')})
                result['references']=refs;self.respond(result);return
            if path.path=='/api/study':
                from vegetation import get_analysis
                result=get_analysis();result['collection']=json.loads((ROOT/'results/study_summary.json').read_text());self.respond(result);return
            if path.path=='/api/bootstrap':self.respond(summary());return
            if path.path=='/api/latest':
                models=[r for r in records() if r.get('asset_type')=='model']
                if not models:self.respond(None);return
                model=models[-1];receipt=json.loads((ROOT/model['run_dir']/'manifest.json').read_text())
                self.respond({'receipt':receipt,'registration':{'iteration':model['iteration'],'records':[r for r in records() if r.get('run_id')==model['run_id']]}});return
            if path.path=='/api/agent-trace':
                p=ROOT/'results/agent_trace.json';self.respond(json.loads(p.read_text()) if p.exists() else None);return
            if path.path=='/api/job':
                value=JOBS.get(one('id'))
                if not value:raise ValueError('Unknown job.')
                self.respond(value);return
            if path.path=='/api/search':
                query=one('q').strip();g=one('group','image');origin=one('origin','All');topic=one('topic','All');page=max(0,int(one('page','0')))
                if g not in {'image','text','drawing','model'}:raise ValueError('Unknown catalogue.')
                with LOCK:
                    if query:
                        hits=ENGINE.search(query,mode=one('mode','Keyword'),top_k=len(records()),origin=origin,topic=topic,groups=g)[g]
                    else:
                        hits=[r for r in records() if group(r)==g and (origin=='All' or r.get('origin','source')==origin) and (topic=='All' or r.get('predicted_label')==topic)]
                    if one('linked')=='1':
                        from vegetation import get_analysis
                        taxa={s['species'] for p in get_analysis()['layers']['Woody']['plots'] for s in p['species_rows']}
                        hits=[r for r in hits if r.get('species') in taxa]
                    self.respond({'items':[asset(r) for r in hits[page*20:(page+1)*20]],'total':len(hits),'page':page,'group':g});return
            if path.path=='/api/asset':
                r=record(one('id'));value=asset(r)
                if r.get('run_dir'):
                    p=ROOT/r['run_dir']/'manifest.json'
                    if p.is_file():value['manifest']=json.loads(p.read_text())
                self.respond(value);return
            if path.path=='/api/history':
                self.respond({'items':[asset(r) for r in reversed(records()) if r.get('asset_type')=='model']});return
            if path.path=='/api/mesh':
                r=record(one('id'));p=ROOT/r.get('mesh_path','')
                if not p.is_file() or p.suffix!='.obj':raise ValueError('Select a 3D model version.')
                vertices=[];faces=[];face_plots=[];current_plot=None
                from vegetation import get_analysis
                names={p['plot_id'].replace('-','_'):p['plot_id'] for p in get_analysis()['layers']['Woody']['plots']}
                for line in p.read_text().splitlines():
                    t=line.split()
                    if t and t[0]=='o':
                        name=' '.join(t[1:]).removeprefix('plot_').split('.')[0]
                        current_plot=next((names[key] for key in sorted(names,key=len,reverse=True) if name==key or re.fullmatch(re.escape(key)+r'[_\.]\d+',name)),None)
                    if t and t[0]=='v':vertices.append([float(x) for x in t[1:4]])
                    elif t and t[0]=='f':
                        faces.append([int(x.split('/')[0])-1 for x in t[1:]]);face_plots.append(current_plot)
                self.respond({'vertices':vertices,'faces':faces,'face_plots':face_plots,'id':r['id']});return
            if path.path.startswith('/files/'):
                p=(ROOT/unquote(path.path[7:])).resolve()
                if not p.is_relative_to(ROOT) or p==ROOT or p.parts[len(ROOT.parts)] not in {'data','derived','results'} or p.suffix.lower() not in {'.jpg','.png','.svg','.obj','.blend','.txt','.csv','.wav','.json'}:raise ValueError('Asset is not available.')
            else:
                name={'/':'index.html','/app.js':'app.js','/study.js':'study.js','/walk.js':'walk.js','/process.js':'process.js','/style.css':'style.css'}.get(path.path)
                if not name:self.respond({'error':'Not found'},404);return
                p=ROOT/'web'/name
            if not p.is_file():self.respond({'error':'Not found'},404);return
            self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
            if p.suffix in {'.blend','.obj','.csv','.wav'}:self.send_header('Content-Disposition','attachment; filename="'+p.name+'"')
            self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(p.read_bytes())
        except Exception as exc:self.respond({'error':str(exc)},400)

if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',8896),Handler)
    print('Gaoligong Vegetation website: http://127.0.0.1:8896',flush=True)
    server.serve_forever()
