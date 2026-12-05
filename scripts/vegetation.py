"""Measured plot-level vegetation analysis, separate from visual reference ML."""
from pathlib import Path
import json,hashlib
import numpy as np
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
ROOT=Path(__file__).resolve().parents[1]
DOI='https://doi.org/10.6084/m9.figshare.30877097.v8'
def load():
 plots=json.loads((ROOT/'data/plot_metadata.json').read_text());rows=json.loads((ROOT/'data/plant_community.json').read_text())
 return plots,rows

def analyse_plots():
 plots,raw=load();plots=sorted(plots,key=lambda r:float(r['Elevation (m)']))
 output={};features={}
 for layer in ['Woody','Tree','Shrub and sapling']:
  rows=[r for r in raw if r['Layer']==layer];species=sorted({r['spLatin'] for r in rows});ids=[r['Plot_ID'] for r in plots]
  matrix=np.zeros((len(ids),len(species)));lookup={p:i for i,p in enumerate(ids)};taxa={s:i for i,s in enumerate(species)}
  for r in rows:matrix[lookup[r['Plot_ID']],taxa[r['spLatin']]]+=float(r['abundance'])
  totals=matrix.sum(1);prob=matrix/np.maximum(totals[:,None],1)
  hellinger=np.sqrt(prob)
  clusters=KMeans(n_clusters=3,n_init=20,random_state=42).fit_predict(hellinger)
  pca=PCA(n_components=2,random_state=42);xy=pca.fit_transform(hellinger)
  stats=[]
  for i,p in enumerate(plots):
   r=[x for x in rows if x['Plot_ID']==p['Plot_ID']];dominant=sorted(r,key=lambda x:float(x['RIV (%)']),reverse=True)
   entry={'id':'plot_'+p['Plot_ID'],'plot_id':p['Plot_ID'],'layer':layer,'elevation_m':float(p['Elevation (m)']),'latitude':float(p['Latitude']),'longitude':float(p['Longitude']),'area_m2':float(p['Area (m2)']),'year':int(p['YearCensusFirst']),'taxon_richness':int((matrix[i]>0).sum()),'stem_count':int(totals[i]),'stem_density_ha':float(totals[i]/(float(p['Area (m2)'])/10000)),'basal_area_m2_ha':sum(float(x['BA (m2/ha)']) for x in r),'shannon':float(-sum(v*np.log(v) for v in prob[i] if v>0)),'cluster':int(clusters[i])+1,'pc1':float(xy[i,0]),'pc2':float(xy[i,1]),'dominant_species':dominant[0]['spLatin'] if dominant else None,'dominant_riv':float(dominant[0]['RIV (%)']) if dominant else 0,'species_rows':[{'species':x['spLatin'],'source_name_cn':x['spCN'],'abundance':int(x['abundance']),'basal_area_m2_ha':float(x['BA (m2/ha)']),'relative_abundance':float(x['RA (%)']),'relative_dominance':float(x['RBA (%)']),'riv':float(x['RIV (%)'])} for x in dominant]}
   stats.append(entry)
  output[layer]={'plots':stats,'species':species,'pca_variance':pca.explained_variance_ratio_.tolist(),'silhouette':float(silhouette_score(hellinger,clusters)),'method':'K-means k=3 on Hellinger-transformed relative abundance; exploratory groups, not verified forest types. PCA uses the same feature matrix.','representation':'Distinct source taxon labels including any unresolved names; these are plot census summaries, not current mountain-wide coverage.'}
  features[layer.replace(' ','_')]=hellinger
 result={'title':'Gaoligong eastern elevational transect','scope':'19 GMT01 plots only; regional photos and checklist taxa are contextual archives, not matched plot observations.','dataset_doi':DOI,'layers':output,'layer_definitions':{'Woody':'All recorded woody stems with DBH ≥ 1 cm','Tree':'DBH ≥ 5 cm','Shrub and sapling':'1 cm ≤ DBH < 5 cm; a DBH-defined stratum, not measured plant height'},'study_year':2013,'record_counts':{'plots':len(plots),'community_rows':len(raw),'woody_rows':sum(r['Layer']=='Woody' for r in raw)},'limitations':['Sampling is one historical transect, not an exhaustive vegetation map.','Different DBH strata overlap with Woody; counts must not be summed across strata.','Photographic observations differ in date and location from census plots. No canopy-cover or species abundance is inferred from crowd-sourced photos.','Exploratory cluster labels do not establish ecological vegetation types or causal elevation effects.']}
 (ROOT/'results/vegetation_analysis.json').write_text(json.dumps(result,indent=2));np.savez_compressed(ROOT/'results/community_features.npz',**features)
 return result

def get_analysis():return json.loads((ROOT/'results/vegetation_analysis.json').read_text())
if __name__=='__main__':
 d=analyse_plots();print(d['record_counts']);print([(p['plot_id'],p['elevation_m'],p['taxon_richness']) for p in d['layers']['Woody']['plots']])
