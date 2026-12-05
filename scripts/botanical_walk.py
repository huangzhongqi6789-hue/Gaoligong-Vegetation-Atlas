"""Original census -> botanical notation + deterministic data-melody translation.

Glyphs encode measurements; they do not reproduce species morphology. Sounds are
synthesised from records and are not field recordings. Both retain source lineage.
"""
from pathlib import Path
import json, hashlib, math, wave, array
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager
ROOT=Path(__file__).resolve().parents[1]
RULES={'glyph_height':'36 + 2.4 × RIV (%) in drawing units; never tree height.',
       'glyph_width':'8 + 3 × sqrt(relative abundance %) in drawing units.',
       'glyph_branches':'1 + floor(relative basal area % / 15), capped at five pairs.',
       'note_pitch':'Taxon-name SHA256 selects one of fourteen pentatonic pitches; pitch is an authored identity code.',
       'note_duration':'0.16 + 0.5 × RIV / 100 seconds.',
       'note_amplitude':'0.10 + 0.15 × relative abundance / 100.',
       'sequence':'Six leading source taxon labels by RIV, one note each; 80 ms gaps.',
       'scope':'One 2013 survey plot per score. Animation steps sampled elevations; it is not vegetation change over time.'}

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def note(species):
 scale=[0,2,4,7,9,12,14,16,19,21,24,26,28,31]
 midi=48+scale[int(hashlib.sha256(species.encode()).hexdigest()[:8],16)%len(scale)]
 return 440*2**((midi-69)/12)
def synthesize(rows,path):
 rate=22050;samples=array.array('h');score=[]
 for r in rows:
  duration=.16+.5*r['riv']/100;freq=note(r['species']);amplitude=.10+.15*r['relative_abundance']/100
  n=int(rate*duration)
  for i in range(n):
   t=i/rate;envelope=min(1,t/.02)*min(1,(duration-t)/.08)
   value=amplitude*envelope*(math.sin(2*math.pi*freq*t)+.20*math.sin(2*math.pi*2*freq*t))
   samples.append(round(24000*value))
  samples.extend([0]*int(rate*.08));score.append({'species':r['species'],'riv':r['riv'],'relative_abundance':r['relative_abundance'],'frequency_hz':freq,'duration_s':duration,'amplitude':amplitude})
 with wave.open(str(path),'wb') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate);f.writeframes(samples.tobytes())
 return score,len(samples)/rate

def card(plot,out):
 from html import escape
 W,H=1200,760;image=Image.new('RGB',(W,H),'#112f29');paint=ImageDraw.Draw(image)
 fontpath=font_manager.findfont('DejaVu Sans');font=lambda size:ImageFont.truetype(fontpath,size)
 svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}">','<rect width="1200" height="760" fill="#112f29"/>']
 def text(x,y,t,size=20,fill='#e7eee3'):
  paint.text((x,y),t,font=font(size),fill=fill);svg.append(f'<text x="{x}" y="{y+size}" font-family="sans-serif" font-size="{size}" fill="{fill}">{escape(str(t))}</text>')
 def line(points,fill,width=2):
  paint.line(points,fill=fill,width=width);svg.append('<polyline points="'+' '.join(f'{x:.2f},{y:.2f}' for x,y in points)+f'" fill="none" stroke="{fill}" stroke-width="{width}"/>')
 def circle(x,y,r,fill):
  paint.ellipse((x-r,y-r,x+r,y+r),fill=fill);svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}"/>')
 text(45,30,'GAOLIGONG / BOTANICAL SCORE',17,'#a5bd99');text(45,75,f"{plot['elevation_m']:.0f} m · {plot['plot_id']}",40)
 text(45,140,f"2013 census · {plot['taxon_richness']} source taxon labels · {plot['stem_count']} stems ({plot.get('layer', 'Woody')}) · Shannon {plot['shannon']:.2f}",20)
 rows=plot['species_rows'][:6]
 for i,r in enumerate(rows):
  x=110+i*194;base=500;h=36+2.4*r['riv'];width=8+3*math.sqrt(r['relative_abundance']);pairs=min(5,1+int(r['relative_dominance']//15));color=['#a8c894','#c5d8a5','#d7b775'][i%3]
  line([(x,base),(x,base-h)],color,3);circle(x,base-h,5,color)
  for j in range(pairs):
   y=base-h*(j+1)/(pairs+1)
   for sign in [-1,1]:
    pts=[]
    for k in range(25):
     t=k/24;pts.append((x+sign*width*math.sin(math.pi*t),y-28*t))
    line(pts,color,2)
  words=r['species'].split();text(x-75,535,words[0],17);text(x-75,561,' '.join(words[1:])[:23],17)
  text(x-75,596,f"RIV {r['riv']:.2f}%",19,'#d7b775');text(x-75,627,f"{r['abundance']} stems · RA {r['relative_abundance']:.1f}%",15)
 text(45,684,'Authored data notation: height = RIV; width = relative abundance. Shapes are symbolic.',16,'#a5bd99')
 text(45,715,'Source: BEST dataset · doi:10.6084/m9.figshare.30877097.v8 · CC BY 4.0',15,'#a5bd99')
 svg.append('</svg>');(out/'botanical_card.svg').write_text('\n'.join(svg));image.save(out/'botanical_card.png')

def main(register=True):
 data=json.loads((ROOT/'results/vegetation_analysis.json').read_text());items=[]
 for plot in data['layers']['Woody']['plots']:
  key={'plot_id':plot['plot_id'],'source_sha256':sha(ROOT/'data/plant_community.json'),'algorithm_sha256':sha(__file__),'version':'botanical-score-v1'}
  ident=hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()[:16];out=ROOT/'derived/botanical_scores'/ident;out.mkdir(parents=True,exist_ok=True)
  card(plot,out);score,duration=synthesize(plot['species_rows'][:6],out/'data_melody.wav')
  outputs={'drawing_png':str((out/'botanical_card.png').relative_to(ROOT)),'drawing_svg':str((out/'botanical_card.svg').relative_to(ROOT)),'audio':str((out/'data_melody.wav').relative_to(ROOT))}
  manifest={**key,'run_id':ident,'run_dir':str(out.relative_to(ROOT)),'title':f"Botanical score · {plot['elevation_m']:.0f} m · {plot['plot_id']}",'description':'Published woody-plant census translated to named botanical data glyphs and a deterministic synthesized melody. No real plant morphology or natural sound is inferred.','parent_ids':['plot_'+plot['plot_id']],'selection':{'image_ids':[],'text_ids':[],'plot_ids':[plot['plot_id']]},'parameters':{'plot_ids':[plot['plot_id']],'layer':'Woody','notation':'botanical-score-v1'},'outputs':outputs,'drawing_representation':'Original botanical data notation; glyph dimensions encode census values, not real plant morphology.','translation_rules':RULES,'score':score,'audio_duration_s':duration,'source_doi':data['dataset_doi'],'output_sha256':{k:sha(ROOT/v) for k,v in outputs.items()}}
  (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
  if register:
   from catalogue import register_run
   registered=register_run(ROOT,manifest)
   rid=next(r['id'] for r in registered['records'] if r['asset_type']=='drawing')
  else:rid=None
  items.append({'plot_id':plot['plot_id'],'elevation_m':plot['elevation_m'],'run_id':ident,'drawing_id':rid,'outputs':outputs,'audio_duration_s':duration,'score':score})
  print('Created botanical score',plot['plot_id'],flush=True)
 result={'rules':RULES,'plots':items,'scope':data['scope'],'kind':'19 derived drawings and synthesized melodies; not independent source items.'};(ROOT/'results/botanical_walk.json').write_text(json.dumps(result,indent=2));return result
if __name__=='__main__':main()
