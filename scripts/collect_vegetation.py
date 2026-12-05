"""Original collectors for BEST plots, GBIF photo records and a regional plant checklist."""
from pathlib import Path
import urllib.request,urllib.parse,ssl,json,csv,io,hashlib,time,shutil,concurrent.futures
from PIL import Image,ImageOps
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT.parents[1]/'work/vegetation_research';CACHE.mkdir(exist_ok=True)
CONTEXT=ssl.create_default_context(cafile='/etc/ssl/cert.pem')
HEAD={'User-Agent':'GaoligongVegetationAtlas/1.0 educational attributed research'}
CHECKLIST='6dad136b-1cb9-46b8-bcb4-9f89d77b47d6'
BOUNDS={'south':25.2,'north':25.5,'west':98.6,'east':99.0}
def fetch(url):
 request=urllib.request.Request(url,headers=HEAD)
 for attempt in range(3):
  try:
   with urllib.request.urlopen(request,context=CONTEXT,timeout=35) as r:return r.read()
  except urllib.error.HTTPError as e:
   if e.code==429:
    pause=int(e.headers.get('Retry-After','30'));time.sleep(min(pause,60))
   elif e.code>=500:time.sleep(2)
   else:raise
 raise RuntimeError('Request failed after bounded retries: '+url)
def api(url,name):
 path=CACHE/name
 if path.exists():return json.loads(path.read_text())
 result=json.loads(fetch(url));path.write_text(json.dumps(result,ensure_ascii=False));time.sleep(.5);return result
def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2))
def csv_rows(path):
 raw=path.read_bytes()
 try:text=raw.decode('utf-8-sig')
 except UnicodeDecodeError:text=raw.decode('gb18030')
 return list(csv.DictReader(io.StringIO(text)))
def export_csv(path,rows):
 fields=['filename']+[k for k in rows[0] if k!='filename']
 with path.open('w',newline='',encoding='utf-8') as f:
  w=csv.DictWriter(f,fields);w.writeheader()
  for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()})
def main():
 meta=api('https://api.figshare.com/v2/articles/30877097','figshare.json')
 for item in meta['files'][:4]:
  target=ROOT/'data/raw'/item['name']
  if not target.exists():
   cached=CACHE/item['name'];target.write_bytes(cached.read_bytes() if cached.exists() else fetch(item['download_url']))
  assert hashlib.md5(target.read_bytes()).hexdigest()==item['computed_md5']
 write(ROOT/'data/raw/figshare_metadata.json',meta)
 stands=csv_rows(ROOT/'data/raw/Table 2 BEST-DataStand.csv')
 plots=[r for r in stands if r['Mountain']=='Gaoligongshan' and r['Plot_ID'].startswith('GMT01-')]
 comm=csv_rows(ROOT/'data/raw/Table 4 BEST-DataComm.csv')
 comm=[r for r in comm if r['Plot_ID'] in {p['Plot_ID'] for p in plots}]
 write(ROOT/'data/plot_metadata.json',plots);write(ROOT/'data/plant_community.json',comm)
 checklist=[]
 for offset in range(0,4000,1000):
  d=api('https://api.gbif.org/v1/species/search?'+urllib.parse.urlencode({'datasetKey':CHECKLIST,'rank':'SPECIES','limit':1000,'offset':offset}),f'taxa_{offset}.json')
  checklist+=d['results']
  if d.get('endOfRecords') or offset+1000>=d['count']:break
 write(ROOT/'data/raw/checklist_metadata.json',api('https://api.gbif.org/v1/dataset/'+CHECKLIST,'checklist_metadata.json'))
 species_in_plots={r['spLatin'] for r in comm}
 candidates=[]
 for offset in range(0,3300,300):
  params={'taxon_key':6,'decimal_latitude':'25.2,25.5','decimal_longitude':'98.6,99.0','media_type':'StillImage','has_coordinate':'true','has_geospatial_issue':'false','limit':300,'offset':offset}
  d=api('https://api.gbif.org/v1/occurrence/search?'+urllib.parse.urlencode(params),f'photos_{offset}.json')
  candidates+=d['results']
  if d.get('endOfRecords'):break
 write(ROOT/'data/raw/occurrence_search.json',candidates)
 existing_path=ROOT/'data/image_catalogue.json';existing=json.loads(existing_path.read_text()) if existing_path.exists() else []
 records={r['id']:r for r in existing};seen={r['sha256'] for r in existing}
 media=[]
 for r in candidates:
  identifier='img_gbif_'+str(r['key'])
  for m in r.get('media',[]):
   url=m.get('identifier','');lic=m.get('license','').lower()
   if 'inaturalist-open-data.s3.amazonaws.com/photos/' not in url or not ('creativecommons.org/' in lic) or '/by-nd/' in lic or '/by-nc-nd/' in lic:continue
   if url in {x['original_photo_url'] for x in existing}:continue
   photo_id=url.split('/photos/')[1].split('/')[0]
   asset_id=identifier+'_'+photo_id
   media.append((r,m,url.replace('/original.','/medium.'),asset_id))
 def download(item):
  r,m,url,identifier=item;target=ROOT/'data/images'/(identifier+'.jpg')
  raw=fetch(url)
  with Image.open(io.BytesIO(raw)) as im:
   im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((500,500));buffer=io.BytesIO();im.save(buffer,'JPEG',quality=90);data=buffer.getvalue()
  return r,m,url,identifier,target,data
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
  pending={};iterator=iter(media)
  for _ in range(3):
   try:x=next(iterator);pending[pool.submit(download,x)]=x
   except StopIteration:break
  while pending and len(records)<500:
   done,_=concurrent.futures.wait(pending,return_when=concurrent.futures.FIRST_COMPLETED)
   for future in done:
    pending.pop(future)
    try:
     r,m,url,identifier,target,data=future.result();sha=hashlib.sha256(data).hexdigest()
     if sha not in seen and len(records)<500:
      target.write_bytes(data);seen.add(sha);name=r.get('species') or r.get('scientificName','Unresolved plant')
      row={'id':identifier,'filename':target.name,'path':str(target.relative_to(ROOT)),'title':name,'description':'Georeferenced plant observation identified by the source as '+name+'. Recorded locality: '+str(r.get('locality','not reported'))+'. Observation date: '+str(r.get('eventDate','not reported'))+'.','species':name,'family':r.get('family'),'genus':r.get('genus'),'latitude':r['decimalLatitude'],'longitude':r['decimalLongitude'],'elevation_m':r.get('elevation'),'coordinate_uncertainty_m':r.get('coordinateUncertaintyInMeters'),'date':r.get('eventDate'),'source_key':str(r['key']),'source_url':'https://www.gbif.org/occurrence/'+str(r['key']),'original_photo_url':m['identifier'],'download_url':url,'photo_page':m.get('references'),'creator':m.get('creator') or m.get('rightsHolder'),'license':m.get('license'),'query_tags':['Gaoligong','regional observation',r.get('family',''),r.get('genus','')],'tags':['Gaoligong',name,r.get('family','')],'sha256':sha,'scope':'Regional reference observation within declared bounds; not one of the BEST survey plots.'}
      records[identifier]=row
      write(existing_path,list(records.values()))
      if len(records)%50==0:print('Downloaded',len(records),'unique images',flush=True)
    except Exception as e:print('Image skipped:',str(e)[:140],flush=True)
    if len(records)<500:
     try:x=next(iterator);pending[pool.submit(download,x)]=x
     except StopIteration:pass
 assert len(records)==500,('Only obtained',len(records))
 images=list(records.values());export_csv(ROOT/'data/image_catalogue.csv',images)
 photo_species={r['species'] for r in images};unique={}
 checklist.sort(key=lambda r:(0 if r.get('canonicalName') in species_in_plots else 1 if r.get('canonicalName') in photo_species else 2,r.get('canonicalName','')))
 for r in checklist:
  name=r.get('canonicalName')
  if name and r.get('taxonomicStatus')=='ACCEPTED' and name not in unique:unique[name]=r
 taxa=list(unique.values())[:500];assert len(taxa)==500
 texts=[]
 for r in taxa:
  identifier='txt_taxon_'+str(r['key']);target=ROOT/'data/text'/(identifier+'.txt');name=r['canonicalName']
  facts={'Scientific name':r['scientificName'],'Canonical name':name,'Family':r.get('family','Not provided'),'Genus':r.get('genus','Not provided'),'Order':r.get('order','Not provided'),'Class':r.get('class','Not provided'),'Taxonomic status':r.get('taxonomicStatus'),'Regional source':'A checklist of seed plant of Gaoligongshan National Nature Reserve','Source taxon identifier':r.get('taxonID',str(r['key']))}
  text='\n'.join(str(k)+': '+str(v) for k,v in facts.items())
  target.write_text(text+'\n');texts.append({'id':identifier,'filename':target.name,'path':str(target.relative_to(ROOT)),'title':name,'description':text,'text':text,'source_key':str(r['key']),'species':name,'family':r.get('family'),'genus':r.get('genus'),'source_url':'https://www.gbif.org/species/'+str(r['key']),'source_dataset':'https://www.gbif.org/dataset/'+CHECKLIST,'tags':[name,r.get('family',''),r.get('genus','')],'query_tags':['Gaoligong','regional checklist',r.get('family','')],'text_sha256':hashlib.sha256(text.encode()).hexdigest(),'scope':'Regional checklist taxon reference; inclusion does not imply presence in the selected survey plots.','representation':'Text serialization of exact source taxonomy fields, not an invented ecological description.'})
 write(ROOT/'data/text_catalogue.json',texts);export_csv(ROOT/'data/text_catalogue.csv',texts)
 write(ROOT/'data/collection_summary.json',{'images':len(images),'independent_taxon_records':len(texts),'study_plots':len(plots),'community_rows_all_layers':len(comm),'community_rows_woody':sum(r['Layer']=='Woody' for r in comm),'survey_species':len(species_in_plots),'observation_bounds':BOUNDS,'survey_scope':'GMT01 eastern transect only','survey_year':sorted({r['YearCensusFirst'] for r in plots}),'dataset_doi':meta['doi'],'dataset_license':meta['license'],'counts_note':'Woody, Tree and Shrub layers overlap; never sum them as independent individuals. Taxon texts serialize original fields; they are not 500 research articles.'})
 write(ROOT/'licenses/image_attribution.json',[{k:r.get(k) for k in ['id','species','source_url','original_photo_url','photo_page','creator','license']} for r in images])
 print('Collection complete',json.loads((ROOT/'data/collection_summary.json').read_text()),flush=True)
if __name__=='__main__':main()
