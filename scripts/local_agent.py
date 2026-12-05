"""Small local planning agent: Ollama JSON plan -> validated retrieval/design tools.

This is a constrained, single-planning-step agent, not an unrestricted autonomous
system. Tool results and any rejected/adjusted parameters remain inspectable.
"""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,asyncio
import requests
import jsonschema

MODEL='qwen3:0.6b'
from analysis import CLASSES
SCHEMA={'type':'object','properties':{'search_query':{'type':'string'},'scene_topic':{'type':'string','enum':CLASSES},'relief':{'type':'number','minimum':0.2,'maximum':4},'line_count':{'type':'integer','minimum':6,'maximum':30},'text_influence':{'type':'number','minimum':0,'maximum':1},'reason':{'type':'string'}},'required':['search_query','scene_topic','relief','line_count','text_influence','reason'],'additionalProperties':False}


def plan_brief(brief,root,model=MODEL):
    root=Path(root)
    system='You plan a botanical data section for the Gaoligong eastern transect. Produce a short English plant reference query (e.g. Rhododendron, leaves or ferns), and bounded design controls. Do not invent ecological measurements, species presence or elevations. relief is vertical design exaggeration; line_count is 6-30 selected taxa; text_influence controls emphasis width. The application uses actual selected census plots and measured values. scene_topic is a visual reference cue, not forest type. Return the requested JSON. Schema: '+json.dumps(SCHEMA)
    payload={'model':model,'stream':False,'think':False,'format':SCHEMA,'options':{'temperature':0,'seed':42,'num_predict':350},'messages':[{'role':'system','content':system},{'role':'user','content':brief}]}
    response=requests.post('http://127.0.0.1:11434/api/chat',json=payload,timeout=(10,180))
    response.raise_for_status();raw=response.json()
    plan=json.loads(raw['message']['content']);jsonschema.validate(plan,SCHEMA)
    if not plan['search_query'].strip() or len(plan['search_query'])>200:raise ValueError('Invalid planner search query.')
    trace={'created_at_utc':datetime.now(timezone.utc).isoformat(),'model':model,'server':'http://127.0.0.1:11434','brief':brief,'plan':plan,'raw_model_response':raw,'schema':SCHEMA,'scope':'One local LLM planning step followed by explicitly allowlisted retrieval and MCP geometry tools; no generated code is executed.'}
    key=hashlib.sha256(brief.encode()).hexdigest()[:10]
    (root/'results'/f'agent_plan_{key}.json').write_text(json.dumps(trace,indent=2))
    return trace


async def run_agent(brief,root,searcher,*,build=True,origin='source',plot_ids=None,metric='riv',layer='Woody'):
    """Plan locally, retrieve actual parents, make live, analyse and register."""
    root=Path(root);trace=await asyncio.to_thread(plan_brief,brief,root)
    p=trace['plan']
    query=p['search_query']
    if p['scene_topic'] not in query.lower().split():query+=' '+p['scene_topic']
    # A derived line drawing may have a different CLIP tag from its source.
    # Retrieve by the planned semantic query; never discard it by a source tag.
    hits=await asyncio.to_thread(searcher.search,query,mode='Semantic',top_k=3,topic='All',origin=origin)
    candidates=[r for group in (('drawing','model','image') if origin=='derived' else ('image','drawing','model')) for r in hits.get(group,[])]
    if not candidates:raise ValueError('No visual parents available in the selected input scope.')
    images=[r['id'] for r in candidates[:2]]
    texts=[r['id'] for r in hits['text'][:2]]
    if origin=='derived':
        # Prefer a drawing for a fresh translation; continuing a model preserves its controls.
        if candidates[0].get('asset_type')=='model':
            images=[candidates[0]['id']];texts=[]
            inherited=candidates[0].get('parameters',{})
            p['line_count']=inherited.get('line_count',p['line_count']);p['text_influence']=inherited.get('text_influence',p['text_influence'])
            plot_ids=inherited.get('plot_ids',plot_ids);metric=inherited.get('metric',metric);layer=inherited.get('layer',layer)
        # Source texts remain available as design evidence while visual input
        # is explicitly restricted to an already generated catalogue asset.
        text_hits=await asyncio.to_thread(searcher.search,query,mode='Semantic',top_k=2,topic='All',origin='source')
        texts=[] if candidates[0].get('asset_type')=='model' else [r['id'] for r in text_hits['text'][:2]]
    trace['tool_calls']=[{'name':'search_catalogues','arguments':{'query':query,'mode':'Semantic','top_k_per_catalogue':3,'topic':'All','origin':origin},'result':{'image_ids':images,'text_ids':texts}}]
    if build:
        from workflow import translate_and_register
        from mcp_client import live_read_scene
        result=await translate_and_register(root,searcher,image_ids=images,text_ids=texts,relief=p['relief'],line_count=p['line_count'],text_influence=p['text_influence'],plot_ids=plot_ids,metric=metric,layer=layer)
        receipt=result['receipt']
        trace['tool_calls'].append({'name':'MCP.build_landscape','arguments':{'image_ids':images,'text_ids':texts,'relief':p['relief'],'line_count':p['line_count'],'text_influence':p['text_influence'],'plot_ids':plot_ids,'metric':metric,'layer':layer},'result':receipt})
        trace['tool_calls'].append({'name':'analyse_and_register','arguments':{'run_id':receipt['run_id']},'result':result['registration']})
        scene=await live_read_scene(root)
        trace['tool_calls'].append({'name':'MCP.read_live_scene','arguments':{},'result':scene})
        trace['workflow_result']=result
    trace['status']='completed'
    (root/'results/agent_trace.json').write_text(json.dumps(trace,indent=2))
    return trace
