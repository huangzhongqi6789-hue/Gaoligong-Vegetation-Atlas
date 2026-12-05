"""Validate actual source assets, model tensors, census, saved live edits and lineage."""
from pathlib import Path
import json,hashlib,csv
import numpy as np
from analysis import validate_catalogues,prepare_features
from catalogue import measure_obj
ROOT=Path(__file__).resolve().parents[1]
def load(p):return json.loads((ROOT/p).read_text())
def vertices(p):return np.array([list(map(float,l.split()[1:4])) for l in (ROOT/p).read_text().splitlines() if l.startswith('v ')])
def main():
 counts=validate_catalogues(ROOT);_,_,features,meta=prepare_features(ROOT)
 assert features['image_embeddings'].shape==(500,512) and features['text_embeddings'].shape==(500,512)
 assert np.isfinite(features['image_embeddings']).all() and np.isfinite(features['text_embeddings']).all()
 for name in ['image_catalogue.csv','text_catalogue.csv']:
  with (ROOT/'data'/name).open() as f:assert next(csv.reader(f))[0]=='filename'
 study=load('results/vegetation_analysis.json');woody=study['layers']['Woody']['plots'];raw=load('data/plant_community.json')
 assert len(woody)==19 and sum(r['Layer']=='Woody' for r in raw)==537
 assert min(p['elevation_m'] for p in woody)==1498 and max(p['elevation_m'] for p in woody)==3204
 assert all(p['year']==2013 and p['area_m2']==1000 for p in woody)
 for layer,d in study['layers'].items():
  for p in d['plots']:
   assert p['stem_count']==sum(r['abundance'] for r in p['species_rows'])
   assert abs(sum(r['relative_abundance'] for r in p['species_rows'])-100)<.2
   assert all(abs(r['riv']-(r['relative_abundance']+r['relative_dominance'])/2)<.011 for r in p['species_rows'])
 proof=load('results/formal_demo.json');assert proof['status']=='passed'
 assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in proof['source_file_sha256'].items())
 a=vertices(proof['capture']['receipt']['outputs']['obj']);b=vertices(proof['continuation']['receipt']['outputs']['obj'])
 assert a.shape==b.shape and np.allclose(a[:,:2],b[:,:2],atol=1e-5) and np.allclose(a[:,2]*1.25,b[:,2],atol=1e-5)
 assert proof['live_scene_before']['fingerprint']!=proof['live_transform']['fingerprint']
 assert proof['continuation']['receipt']['vegetation_design']['data_values']==proof['capture']['receipt']['vegetation_design']['data_values']
 rows=load('results/derived_catalogue.json');all_ids={r['id'] for r in load('results/catalogue.json')+rows}
 for r in rows:
  assert r['parent_ids'] and set(r['parent_ids'])<=all_ids
  for kind,path in r['asset_paths'].items():assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==r['asset_sha256'][kind]
  if r['asset_type']=='model':assert measure_obj(ROOT/r['mesh_path'])['vertex_count']==r['geometry_measurements']['vertex_count']
 for p in ROOT.glob('*.ipynb'):
  nb=json.loads(p.read_text());code=[c for c in nb['cells'] if c['cell_type']=='code']
  assert code and all(c['execution_count'] is not None for c in code)
  assert not any(o['output_type']=='error' for c in code for o in c['outputs'])
 walk=load('results/botanical_walk.json');assert len(walk['plots'])==19
 import wave
 plots={p['plot_id']:p for p in woody}
 for item in walk['plots']:
  source=plots[item['plot_id']]['species_rows'][:6]
  assert [n['species'] for n in item['score']]==[r['species'] for r in source]
  assert all(n['riv']==r['riv'] and n['relative_abundance']==r['relative_abundance'] for n,r in zip(item['score'],source))
  assert item['drawing_id'] in all_ids
  with wave.open(str(ROOT/item['outputs']['audio'])) as audio:
   assert audio.getframerate()==22050 and audio.getnchannels()==1
   assert abs(audio.getnframes()/audio.getframerate()-item['audio_duration_s'])<1e-8
 trace=load('results/agent_trace.json');assert trace['status']=='completed' and len(trace['tool_calls'])>=4
 report={'status':'passed','source_validation':counts,'image_features':list(features['image_embeddings'].shape),'text_features':list(features['text_embeddings'].shape),'plots':19,'woody_rows':537,'models':sum(r['asset_type']=='model' for r in rows),'drawings':sum(r['asset_type']=='drawing' for r in rows),'derived_records':len(rows),'botanical_score_drawings':19,'synthesized_data_melodies':19,'saved_live_continuation_evidence_verified':True,'current_live_connection':'not_checked','unchanged_source_files_verified':True,'notebooks_executed_without_errors':True,'saved_ollama_model':trace['model'],'saved_agent_tools':[c['name'] for c in trace['tool_calls']]}
 (ROOT/'results/validation_report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));return report
if __name__=='__main__':main()
