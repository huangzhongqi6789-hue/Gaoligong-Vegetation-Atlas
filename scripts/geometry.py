"""Measured vegetation data -> editable species-by-elevation section, not terrain."""
from pathlib import Path
import json,hashlib,re
import numpy as np
from PIL import Image
import matplotlib
import matplotlib.pyplot as plt
from vegetation import get_analysis

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def make_geometry(root,image_ids,text_ids=None,relief=1.5,line_count=14,text_influence=.6,plot_ids=None,metric='riv',layer='Woody'):
 root=Path(root).resolve();texts=list(text_ids or []);image_ids=list(image_ids)
 if not 1<=len(image_ids)<=6 or len(texts)>3:raise ValueError('Choose 1–6 visual references and up to 3 taxon references.')
 if not .2<=float(relief)<=4 or not 6<=int(line_count)<=30 or not 0<=float(text_influence)<=1:raise ValueError('Design controls are outside their bounds.')
 analysis=get_analysis()
 if layer not in analysis['layers'] or metric not in ['riv','relative_abundance','basal_area_m2_ha']:raise ValueError('Unknown layer or metric.')
 all_plots=analysis['layers'][layer]['plots'];lookup={r['id']:r for r in json.loads((root/'results/catalogue.json').read_text())}
 derived_path=root/'results/derived_catalogue.json'
 if derived_path.exists():lookup.update({r['id']:r for r in json.loads(derived_path.read_text())})
 for ident in image_ids+texts:
  if ident not in lookup:raise ValueError('Unknown reference '+ident)
 model_parent=next((lookup[i] for i in image_ids if lookup[i].get('asset_type')=='model'),None)
 if model_parent:
  if len(image_ids)!=1 or texts:raise ValueError('Continue one model alone. Its original taxon focus is inherited; select a photo to choose new references.')
  inherited=model_parent.get('parameters',{})
  if int(line_count)!=int(inherited.get('line_count',line_count)) or float(text_influence)!=float(inherited.get('text_influence',text_influence)):raise ValueError('Taxon count and emphasis are inherited when continuing a captured mesh. Only vertical scale can change.')
  if inherited.get('layer',layer)!=layer or inherited.get('metric',metric)!=metric or (plot_ids and set(plot_ids)!=set(inherited.get('plot_ids',plot_ids))):raise ValueError('To change census plots, stratum or metric, select a source photo instead of continuing a captured model.')
 ids=plot_ids or (model_parent.get('parameters',{}).get('plot_ids') if model_parent else None) or [all_plots[i]['plot_id'] for i in [0,len(all_plots)//2,-1]]
 plots=[r for r in all_plots if r['plot_id'] in ids]
 if len(plots)!=len(set(ids)) or not 1<=len(plots)<=6:raise ValueError('Choose 1–6 actual study plots.')
 photo=[]
 for ident in image_ids:
  with Image.open(root/lookup[ident]['path']) as im:photo.append(np.asarray(im.convert('RGB').resize((64,64)),dtype=float)/255)
 palette=np.mean([x.mean((0,1)) for x in photo],axis=0)
 brightness=float(np.mean([x.mean() for x in photo]));spacing=1.25+.65*brightness
 named={lookup[t].get('species',lookup[t].get('title','')) for t in texts}
 values={}
 for plot in plots:
  for row in plot['species_rows']:values[row['species']]=values.get(row['species'],0)+row[metric]
 chosen=sorted(values,key=lambda s:(s not in named,-values[s],s))[:int(line_count)]
 params={'relief':float(relief),'line_count':int(line_count),'text_influence':float(text_influence),'plot_ids':[r['plot_id'] for r in plots],'metric':metric,'layer':layer}
 source_hash={i:digest(root/lookup[i]['path']) for i in image_ids+texts}
 if model_parent:source_hash[model_parent['id']+'_mesh']=digest(root/model_parent['mesh_path'])
 data_hash=digest(root/'data/plant_community.json')
 key={'version':'vegetation-section-v1','parameters':params,'image_ids':image_ids,'text_ids':texts,'source_sha256':source_hash,'community_sha256':data_hash,'plot_metadata_sha256':digest(root/'data/plot_metadata.json'),'analysis_sha256':digest(root/'results/vegetation_analysis.json'),'algorithm_sha256':digest(Path(__file__))}
 run_id=hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()[:16];out=root/'derived/runs'/run_id;out.mkdir(parents=True,exist_ok=True)
 maximum=100. if metric!='basal_area_m2_ha' else max(x[metric] for p in all_plots for x in p['species_rows'])
 heights=np.zeros((len(chosen),len(plots)));raw_values=np.zeros_like(heights)
 obj=['# Real vegetation census values translated to an abstract spatial section','mtllib terrain.mtl'];mtl=[];records=[];offset=0
 elev_min=all_plots[0]['elevation_m'];elev_span=all_plots[-1]['elevation_m']-elev_min
 for pi,plot in enumerate(plots):
  name='plot_'+plot['plot_id'];obj.append('o '+name.replace('-','_'));obj.append('usemtl plot_'+str(pi))
  group_color=[(.24,.48,.37),(.52,.65,.34),(.72,.56,.36)][plot['cluster']-1]
  color=np.clip(.75*np.array(group_color)+.25*palette,0,1);mtl+=['newmtl plot_'+str(pi),'Kd '+' '.join(str(v) for v in color),'']
  source_rows={r['species']:r for r in plot['species_rows']}
  for si,species in enumerate(chosen):
   value=source_rows.get(species,{}).get(metric,0);raw_values[si,pi]=value
   if value<=0:continue
   h=.1+float(relief)*6*value/maximum;heights[si,pi]=h
   x=18*(plot['elevation_m']-elev_min)/elev_span;y=-si*spacing;w=.32*(1+float(text_influence)*.8*(species in named));d=.65
   verts=[(x-w,y-d,0),(x+w,y-d,0),(x+w,y+d,0),(x-w,y+d,0),(x-w,y-d,h),(x+w,y-d,h),(x+w,y+d,h),(x-w,y+d,h)]
   obj+=['v '+' '.join(f'{v:.7f}' for v in point) for point in verts]
   for face in [(1,4,3,2),(5,6,7,8),(1,2,6,5),(2,3,7,6),(3,4,8,7),(4,1,5,8)]:obj.append('f '+' '.join(str(offset+j) for j in face))
   offset+=8
  records.append({'parent_id':name,'plot_id':plot['plot_id'],'elevation_m':plot['elevation_m'],'cluster':plot['cluster'],'taxon_richness':plot['taxon_richness'],'selected_values':{s:source_rows.get(s,{}).get(metric,0) for s in chosen}})
 continuation=next((lookup[i] for i in image_ids if lookup[i].get('asset_type')=='model' and lookup[i].get('mesh_path')),None)
 if continuation:
  # Continue the actual captured mesh, preserving edits instead of recreating it from a view.
  source=(root/continuation['mesh_path']).read_text().splitlines();obj=[]
  old_scale=float(continuation.get('parameters',{}).get('relief',relief));ratio=float(relief)/max(old_scale,.2)
  for line in source:
   if line.startswith('v '):
    v=list(map(float,line.split()[1:4]));v[2]*=ratio;line='v '+' '.join(f'{x:.8f}' for x in v)
   obj.append(line)
  records=[{'parent_id':continuation['id'],'captured_mesh':continuation['mesh_path'],'vertical_scale_ratio':ratio}]
  inherited_design=json.loads((root/continuation['run_dir']/'manifest.json').read_text())['vegetation_design']
  chosen=inherited_design['species'];raw_values=np.array(inherited_design['data_values'],dtype=float)
  offset=sum(line.startswith('v ') for line in obj)
 (out/'terrain.obj').write_text('\n'.join(obj)+'\n');(out/'terrain.mtl').write_text('\n'.join(mtl))
 fig,ax=plt.subplots(figsize=(max(5,len(plots)*1.3),max(4,len(chosen)*.27)))
 picture=ax.imshow(raw_values,aspect='auto',cmap='YlGn',vmin=0,vmax=max(float(raw_values.max()),1))
 ax.set_xticks(range(len(plots)),[f'{p["elevation_m"]:.0f} m\n{p["plot_id"]}' for p in plots],fontsize=8)
 ax.set_yticks(range(len(chosen)),chosen,fontsize=7);ax.set_title('Published plot values · '+layer+' · '+metric,fontsize=11)
 fig.colorbar(picture,ax=ax,shrink=.7);fig.tight_layout();fig.savefig(out/'drawing_only.png',dpi=140);fig.savefig(out/'drawing.svg');plt.close(fig)
 parents=list(dict.fromkeys(image_ids+texts+['plot_'+r['plot_id'] for r in plots]));selection={'image_ids':image_ids,'text_ids':texts,'plot_ids':[r['plot_id'] for r in plots]}
 design={'question':'How do woody plant composition and dominance vary along the GMT01 elevational transect?','metric':metric,'layer':layer,'plots':[{'plot_id':p['plot_id'],'elevation_m':p['elevation_m'],'year':p['year']} for p in plots],'species':chosen,'data_values':raw_values.tolist(),'scale_maximum':maximum,'height_rule':'Height = 0.1 + relief * 6 * recorded_value / fixed study-wide metric scale. Height is not plant height or terrain elevation.','x_rule':'X follows actual plot elevation, normalized over the complete GMT01 study range.','y_rule':'Y indexes selected species. Reference image brightness changes design spacing only.','reference_rule':'Image supplies a palette and spacing. Selected checklist taxa affect focus/order and emphasis width; they do not alter measured values.','highlighted_taxa':sorted(named&set(values)),'continuation':bool(continuation),'continuation_note':'A selected registered model continues actual captured OBJ vertices; biological values remain inherited provenance, not newly inferred measurements.' if continuation else 'Generated from original census rows.','source_doi':analysis['dataset_doi'],'year':2013,'group_rule':'Color groups derive from exploratory Hellinger/K-means clustering, with a reference-image palette blend.'}
 if continuation:
  inherited=json.loads((root/continuation['run_dir']/'manifest.json').read_text()).get('vegetation_design',{})
  design={**inherited,'continuation':True,'continuation_note':'Actual captured OBJ vertices retained; vertical coordinates scaled by the declared exaggeration ratio. Census values are inherited provenance.'}
 manifest={**key,'run_id':run_id,'run_dir':str(out.relative_to(root)),'selection':selection,'parameters':params,'parent_ids':parents,'source_sha256':source_hash,'records':records,'vegetation_design':design,'design_intent':{'literal_evidence':[],'authored_rules':[],'evidence_policy':'Raw numeric census evidence and authored design scaling are distinguished.'},'interpretation':'Editable botanical data section, not a reconstruction of the mountain, canopy, forest stand or individual tree heights.','outputs':{'obj':str((out/'terrain.obj').relative_to(root)),'mtl':str((out/'terrain.mtl').relative_to(root)),'drawing_only_png':str((out/'drawing_only.png').relative_to(root)),'drawing_png':str((out/'drawing_only.png').relative_to(root)),'drawing_svg':str((out/'drawing.svg').relative_to(root))},'geometry_counts':{'vertices':offset}}
 manifest['output_sha256']={k:digest(root/v) for k,v in manifest['outputs'].items()};(out/'manifest.json').write_text(json.dumps(manifest,indent=2));return manifest
