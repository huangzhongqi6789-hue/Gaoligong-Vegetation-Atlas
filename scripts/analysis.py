"""Actual ML analysis and balanced retrieval for two independent landscape catalogues."""
from pathlib import Path
import os,json,hashlib,importlib.metadata
import numpy as np
import pandas as pd
from PIL import Image
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import NMF,PCA
from sklearn.cluster import KMeans

CLASSES=['broadleaf','needles','flowers','fruit','bark','fern','specimen','habitat']
DESCRIPTIONS=['broad green leaves on a plant','needle like conifer foliage','flowers on a plant','fruit or seed structures on a plant','tree bark and woody stems','fern fronds','a pressed herbarium plant specimen','a whole plant in its surrounding habitat']
MODEL_ID='openai/clip-vit-base-patch32'
SEED=42
ENCODING_VERSION='clip70-meanpool-v1'

def feature_config():
    return {'model_id':MODEL_ID,'classes':CLASSES,'descriptions':DESCRIPTIONS,'encoding_version':ENCODING_VERSION,'text_window_size_tokens':70,'image_prompt_ensemble':[f'a botanical observation photograph showing {d}.' for d in DESCRIPTIONS]+[f'a close up plant image showing {d}.' for d in DESCRIPTIONS]}

_MODEL=None
_PROCESSOR=None


def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()


def load_model():
    global _MODEL,_PROCESSOR
    if _MODEL is None:
        import torch
        from transformers import CLIPModel,CLIPProcessor
        torch.manual_seed(SEED);torch.set_num_threads(4)
        source=os.getenv('CLIP_MODEL_DIR',MODEL_ID)
        _PROCESSOR=CLIPProcessor.from_pretrained(source,use_fast=False)
        _MODEL=CLIPModel.from_pretrained(source).to('cpu').eval()
    return _MODEL,_PROCESSOR


def encode_texts(documents):
    """Process every token through <=70-token windows, then pool per original document.

    Windows are internal model inputs, never counted as separate dataset records.
    This avoids silently discarding the end of a source text at CLIP's 77-token limit.
    """
    import torch
    model,processor=load_model()
    windows=[];owners=[];counts=[]
    for i,text in enumerate(documents):
        ids=processor.tokenizer.encode(text,add_special_tokens=False,verbose=False)
        pieces=[ids[s:s+70] for s in range(0,len(ids),70)] or [[]]
        counts.append(len(pieces))
        for piece in pieces:
            windows.append(processor.tokenizer.decode(piece));owners.append(i)
    features=[]
    with torch.inference_mode():
        for s in range(0,len(windows),16):
            batch=processor(text=windows[s:s+16],return_tensors='pt',padding=True,truncation=True,max_length=77)
            v=model.get_text_features(**batch)
            features.append(torch.nn.functional.normalize(v,dim=-1).cpu().numpy())
    values=np.concatenate(features);pooled=np.zeros((len(documents),values.shape[1]),dtype=np.float32)
    for i,v in zip(owners,values): pooled[i]+=v
    pooled/=np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-9)
    return pooled,counts


def encode_images(paths):
    import torch
    model,processor=load_model();out=[]
    with torch.inference_mode():
        for s in range(0,len(paths),8):
            batch_images=[]
            for path in paths[s:s+8]:
                with Image.open(path) as im: batch_images.append(im.convert('RGB'))
            batch=processor(images=batch_images,return_tensors='pt')
            v=model.get_image_features(**batch)
            out.append(torch.nn.functional.normalize(v,dim=-1).cpu().numpy())
    return np.concatenate(out)


def source_hash(root,images,texts):
    payload={'images':[(r['id'],digest(root/r['path'])) for r in images], 'texts':[(r['id'],digest(root/r['path']),r.get('text',r.get('description',''))) for r in texts]}
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()


def prepare_features(root,recompute=False):
    root=Path(root)
    images=json.loads((root/'data/image_catalogue.json').read_text())
    texts=json.loads((root/'data/text_catalogue.json').read_text())
    input_hash=source_hash(root,images,texts)
    target=root/'results/features.npz';meta_path=root/'results/model_metadata.json'
    if target.exists() and not recompute:
        meta=json.loads(meta_path.read_text())
        if meta['input_sha256']!=input_hash: raise ValueError('Sources changed; recompute the features.')
        if any(meta.get(k)!=v for k,v in feature_config().items()): raise ValueError('Model configuration or encoding version changed; recompute the features.')
        print('Loaded actual cached CLIP outputs; source file hashes verified.')
        return images,texts,dict(np.load(target)),meta
    image_v=encode_images([root/r['path'] for r in images])
    text_v,counts=encode_texts([r.get('text',r.get('description','')) for r in texts])
    # Fixed ensemble and taxonomy, declared before examining predictions.
    prompts=[f'a botanical observation photograph showing {d}.' for d in DESCRIPTIONS]
    prompts += [f'a close up plant image showing {d}.' for d in DESCRIPTIONS]
    p,_=encode_texts(prompts);p=p.reshape(2,len(CLASSES),-1).mean(0);p/=np.linalg.norm(p,axis=1,keepdims=True)
    text_p,_=encode_texts(DESCRIPTIONS)
    query_words=['leaf','broadleaf','needles','flowers','fruit','bark','fern','specimen','habitat','Rhododendron','Gaoligong','forest']
    q,_=encode_texts(query_words)
    features={'image_embeddings':image_v,'text_embeddings':text_v,'image_prototypes':p,'text_prototypes':text_p,'query_words':np.array(query_words),'query_embeddings':q}
    np.savez_compressed(target,**features)
    weights=Path(os.getenv('CLIP_MODEL_DIR',''))/'model.safetensors'
    meta={**feature_config(),'image_prompt_ensemble':prompts,'seed':42,'device':'cpu','input_sha256':input_hash,'weights_sha256':digest(weights) if weights.is_file() else None,'image_count':len(images),'text_count':len(texts),'text_window_counts':counts,'text_window_size_tokens':70,'text_processing':'Mean-pool normalised embeddings across all source text windows; windows are not dataset records.','versions':{p:importlib.metadata.version(p) for p in ['torch','transformers','scikit-learn','numpy']},'limitations':['General image-text encoder, not a terrain or geographic reconstruction model.','The source search queries are provenance, not expert class labels. No classification accuracy is claimed.','Raw cosine scores are ranked separately within each modality; they are not directly mixed.']}
    meta_path.write_text(json.dumps(meta,indent=2))
    print(f'Actual CLIP inference completed: {len(images)} images and {len(texts)} original documents.')
    return images,texts,features,meta


def weights(logits):
    x=30*logits;x-=x.max(axis=1,keepdims=True);e=np.exp(x);return e/e.sum(axis=1,keepdims=True)


def analyse(root,images,texts,features):
    root=Path(root);rows=[]
    for modality,records,key,proto in [('image',images,'image_embeddings','image_prototypes'),('text',texts,'text_embeddings','text_prototypes')]:
        w=weights(features[key]@features[proto].T)
        clusters=KMeans(n_clusters=8,random_state=SEED,n_init=10).fit_predict(features[key])
        for record,prob,cluster in zip(records,w,clusters):
            r={**record,'modality':modality,'semantic_weights':prob.tolist(),'predicted_label':CLASSES[int(prob.argmax())],'relative_weight':float(prob.max()),'cluster':int(cluster),'model_entropy':float(-(prob*np.log(prob+1e-12)).sum()/np.log(len(CLASSES)))}
            if modality=='image':
                with Image.open(root/r['path']) as im: pixels=np.asarray(im.convert('RGB'),dtype=float)/255
                r['mean_rgb']=pixels.mean((0,1)).tolist()
                gray=pixels.mean(2)
                r['edge_energy']=float((abs(np.diff(gray,axis=0)).mean()+abs(np.diff(gray,axis=1)).mean())/2)
            rows.append(r)
    # Text topics are descriptive, fitted only to the collected original documents.
    tfidf=TfidfVectorizer(stop_words='english',ngram_range=(1,2),min_df=2,max_df=.85,max_features=4000)
    matrix=tfidf.fit_transform([r.get('text',r.get('description','')) for r in texts])
    nmf=NMF(n_components=8,init='nndsvda',random_state=SEED,max_iter=1000)
    topic_w=nmf.fit_transform(matrix);vocab=np.array(tfidf.get_feature_names_out())
    topics=[{'topic':i,'terms':vocab[np.argsort(t)[-10:][::-1]].tolist(),'count':int((topic_w.argmax(1)==i).sum())} for i,t in enumerate(nmf.components_)]
    for r,w in zip(rows[len(images):],topic_w):r['nmf_topic']=int(w.argmax())
    (root/'results/catalogue.json').write_text(json.dumps(rows,indent=2))
    (root/'results/text_topics.json').write_text(json.dumps(topics,indent=2))
    pd.DataFrame(rows).drop(columns=['semantic_weights','mean_rgb'],errors='ignore').to_csv(root/'results/analysis_summary.csv',index=False)
    return rows,topics


class SearchEngine:
    """Rank each modality independently. Never compare raw image and text scores."""
    def __init__(self,root,rows,features):
        self.root=Path(root);self.rows=rows;self.features=features
        self.query_cache=dict(zip(features['query_words'].tolist(),features['query_embeddings']))
        self.groups={m:[r for r in rows if r['modality']==m] for m in ['image','text']}
        self.vectorizers={};self.matrices={}
        for modality,records in self.groups.items():
            docs=[str(r.get('title',''))+' '+str(r.get('description',''))+' '+str(r.get('text',''))+' '+' '.join(r.get('query_tags',[])) for r in records]
            vectorizer=TfidfVectorizer(stop_words='english',ngram_range=(1,2))
            self.matrices[modality]=vectorizer.fit_transform(docs);self.vectorizers[modality]=vectorizer

    def search(self,query,mode='Keyword',top_k=6,topic='All'):
        query=query.strip();result={'image':[],'text':[]}
        if not query:return result
        q=None
        if mode=='Semantic':
            if query.lower() not in self.query_cache:self.query_cache[query.lower()]=encode_texts([query])[0][0]
            q=self.query_cache[query.lower()]
        for modality,records in self.groups.items():
            if mode=='Semantic': scores=self.features[modality+'_embeddings']@q
            elif mode=='Model tag':
                terms=query.lower().split()
                hits=[j for j,c in enumerate(CLASSES) if c in terms or query.lower()==c]
                scores=np.array([sum(r['semantic_weights'][j] for j in hits) for r in records])
            else:
                scores=(self.matrices[modality]@self.vectorizers[modality].transform([query]).T).toarray().ravel()
            for i in np.argsort(-scores,kind='stable'):
                r=records[int(i)]
                if topic!='All' and r['predicted_label']!=topic: continue
                if mode!='Semantic' and scores[i]<=0:continue
                result[modality].append({**r,'retrieval_score':float(scores[i]),'retrieval_rank':len(result[modality])+1,'retrieval_mode':mode})
                if len(result[modality])>=top_k:break
        return result


def validate_catalogues(root):
    root=Path(root);images=json.loads((root/'data/image_catalogue.json').read_text());texts=json.loads((root/'data/text_catalogue.json').read_text())
    assert len(images)>=500 and len(texts)>=500
    assert len({r['id'] for r in images+texts})==len(images)+len(texts)
    image_hashes=[]
    for r in images:
        p=root/r['path'];h=digest(p)
        assert h==r['sha256'],'Image file changed: '+r['id']
        image_hashes.append(h)
        with Image.open(p) as im: im.verify()
    assert len(set(image_hashes))==len(images),'Duplicate downloaded image pixels/files'
    assert len({r['source_key'] for r in texts})==len(texts),'Taxon records must be distinct original checklist entries'
    for r in texts:
        p=root/r['path'];assert p.is_file()
        actual=p.read_text()
        assert actual.rstrip('\n')==r['text'],'Text file/JSON mismatch: '+r['id']
        assert hashlib.sha256(r['text'].encode()).hexdigest()==r['text_sha256'],'Text content hash mismatch: '+r['id']
    return {'images':len(images),'text_documents':len(texts),'unique_image_files':len(set(image_hashes)),'unique_source_taxon_records':len({r['source_key'] for r in texts})}
