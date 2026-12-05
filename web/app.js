const $=id=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const state={group:'image',page:0,selected:new Map(),history:[],latest:null,busy:false};
const note=(text,error=false)=>{$('notice').textContent=text;$('notice').className=error?'error':''};
async function api(url,options){const r=await fetch(url,options);const j=await r.json();if(!r.ok)throw Error(j.error||r.statusText);return j}
function view(name){if(name!=='study'&&typeof stopWalk==='function')stopWalk();document.querySelectorAll('.view').forEach(e=>e.classList.toggle('hidden',e.id!==name));document.querySelectorAll('nav button').forEach(e=>e.classList.toggle('active',e.dataset.view===name));if(name==='studio')selection();if(name==='versions')history();window.scrollTo({top:0,behavior:'smooth'})}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>view(b.dataset.view));
$('open-studio').onclick=()=>view('studio');
function selectedVisuals(){return [...state.selected.values()].filter(r=>r.modality==='image')}
function selectedTexts(){return [...state.selected.values()].filter(r=>r.modality==='text')}
function selection(){
 const parent=selectedVisuals().find(r=>r.asset_type==='model');
 if(parent&&typeof study!=='undefined'&&study){const p=parent.parameters;state.plotIds=new Set(p.plot_ids);$('studio-layer').value=p.layer;$('studio-metric').value=p.metric;$('lines').value=p.line_count;$('influence').value=p.text_influence;$('lines-value').value=p.line_count;$('influence-value').value=p.text_influence;renderPlotPicker()}
 ['studio-layer','studio-metric','lines','influence'].forEach(id=>$(id).disabled=!!parent);if($('plot-picker'))$('plot-picker').querySelectorAll('input').forEach(e=>e.disabled=!!parent);
 $('visual-count').textContent=selectedVisuals().length;$('text-count').textContent=selectedTexts().length;
 $('basket-items').textContent=[...state.selected.values()].slice(0,3).map(r=>(r.title||r.id).replace(/^File:/,'').slice(0,26)).join(' · ');
 $('studio-selection').innerHTML=[...state.selected.values()].map(r=>'<span class="chip">'+esc((r.title||r.id).slice(0,48))+'<button data-remove="'+esc(r.id)+'" aria-label="Remove parent">×</button></span>').join('')||'<p class="hint">Your selection is empty. Choose materials in the Archive.</p>';
 $('studio-selection').querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>{state.selected.delete(b.dataset.remove);selection();updateChecks()});
}
function toggle(r){if(r.asset_type==='model'&&!state.selected.has(r.id)){state.selected.clear();state.selected.set(r.id,r);selection();updateChecks();note('Continuing actual captured mesh. Only vertical scale changes; census and taxon focus are inherited.');return}if(r.asset_type!=='model'&&selectedVisuals().some(x=>x.asset_type==='model'))state.selected.clear();if(state.selected.has(r.id))state.selected.delete(r.id);else{const count=r.modality==='text'?selectedTexts().length:selectedVisuals().length;if(count>=(r.modality==='text'?3:6)){note('Choose at most 6 visuals and 3 texts.',true);return}state.selected.set(r.id,r)}selection();updateChecks()}
function updateChecks(){document.querySelectorAll('.card').forEach(c=>{const on=state.selected.has(c.dataset.id);c.classList.toggle('chosen',on);c.querySelector('.choose').textContent=on?'✓':'+';c.querySelector('.choose').setAttribute('aria-pressed',String(on))})}
$('clear-selection').onclick=()=>{state.selected.clear();selection();updateChecks()};
async function bootstrap(){
 const b=await api('/api/bootstrap');
 $('counts').innerHTML=[['Images',b.source_images],['Taxa',b.source_texts],['Drawings',b.counts.drawing],['Models',b.counts.model]].map(x=>'<div><b>'+x[1]+'</b><small>'+x[0]+'</small></div>').join('');
 if($('topic').options.length===1)b.classes.forEach(c=>$('topic').add(new Option(c,c)));
}
async function search(){
 try{
  $('cards').innerHTML='<div class="empty">Reading the archive…</div>';
  const q=new URLSearchParams({q:$('query').value,mode:$('method').value,origin:$('origin').value,topic:$('topic').value,group:state.group,page:state.page,linked:$('census-linked').checked?'1':'0'});
  const data=await api('/api/search?'+q);
  $('result-count').textContent=data.total+' '+({image:'images and rendered views',text:'taxon reference records',drawing:'generated drawings',model:'model versions'}[state.group]);
  $('rank-note').textContent=$('query').value?'Ranked within this catalogue · '+$('method').value:'Original records and traceable derivatives';
  $('cards').innerHTML=data.items.map(r=>{
   const visual=r.modality==='image'?'<img loading="lazy" class="card-picture" src="'+esc(r.preview_url)+'" alt="'+esc(r.title||r.id)+'">':'<div class="text-preview">'+esc((r.text||r.description||'').slice(0,300))+'</div>';
   return '<article class="card" data-id="'+esc(r.id)+'" data-kind="'+esc(state.group)+'">'+visual+'<span class="kind">'+esc(r.origin==='derived'?(r.asset_type+' / ITER '+r.iteration):'SOURCE / '+r.modality)+'</span><button class="choose" aria-label="Select '+esc((r.title||r.id).slice(0,80))+'">+</button><div class="card-body"><h3 title="'+esc(r.title)+'">'+esc((r.title||r.id).replace(/^File:/,''))+'</h3><div class="card-bottom"><span class="tag">'+esc(r.modality==='text'?'NMF topic '+r.nmf_topic:(r.predicted_label||'visual cue'))+'</span><button class="inspect">Inspect</button></div></div></article>'
  }).join('')||'<div class="empty">No matching records. Try another query, origin or model filter.</div>';
  $('cards').querySelectorAll('.card').forEach((c,i)=>{c.querySelector('.choose').onclick=()=>toggle(data.items[i]);c.querySelector('.inspect').onclick=()=>details(data.items[i].id);c.querySelector('.card-picture,.text-preview').onclick=()=>details(data.items[i].id)});
  updateChecks();$('page-number').textContent=(data.total?data.page+1:0)+' / '+Math.ceil(data.total/20);$('prev').disabled=data.page===0;$('next').disabled=(data.page+1)*20>=data.total;
 }catch(e){$('cards').innerHTML='<div class="empty">'+esc(e.message)+'</div>';note(e.message,true)}
}
$('search-form').onsubmit=e=>{e.preventDefault();state.page=0;search()};
['origin','topic','census-linked'].forEach(id=>$(id).onchange=()=>{state.page=0;search()});
document.querySelectorAll('[data-group]').forEach(b=>b.onclick=()=>{state.group=b.dataset.group;state.page=0;const derivedOnly=['drawing','model'].includes(state.group);$('census-linked').disabled=derivedOnly;if(derivedOnly)$('census-linked').checked=false;$('topic').value='All';$('topic').disabled=state.group==='text';document.querySelectorAll('[data-group]').forEach(x=>x.classList.toggle('active',x===b));search()});
$('prev').onclick=()=>{state.page--;search()};$('next').onclick=()=>{state.page++;search()};
['relief','lines','influence'].forEach(id=>$(id).oninput=()=>$(id+'-value').value=$(id).value);
function metrics(r){const g=r.geometry_measurements;if(!g)return '';return '<div class="metric-grid"><div><b>'+g.vertex_count.toLocaleString()+'</b><small>Vertices</small></div><div><b>'+g.face_count.toLocaleString()+'</b><small>Faces</small></div><div><b>'+g.surface_area.toFixed(2)+'</b><small>Surface area · scene units²</small></div></div>'}
async function details(id){
 try{const r=await api('/api/asset?id='+encodeURIComponent(id));const m=r.manifest||{};
 $('detail-body').innerHTML='<p class="eyebrow">'+esc(r.group)+' / '+esc(r.origin)+'</p><h2>'+esc(r.title||r.id)+'</h2>'+(r.group==='model'?'<canvas id="detail-mesh" aria-label="Interactive 3D model preview"></canvas><p class="canvas-note">Drag to orbit · scroll to zoom · actual OBJ geometry</p>':r.preview_url?'<img src="/files/'+esc(r.path)+'" alt="'+esc(r.title)+'">':'<p>'+esc(r.text||r.description)+'</p>')+
 (r.modality==='text'?'':'<p>'+esc(r.description||'')+'</p>')+(r.asset_paths?.audio?'<audio controls src="/files/'+esc(r.asset_paths.audio)+'"></audio>':'')+censusLinks(r)+metrics(r)+'<div class="preview-actions"><button id="detail-select" class="primary">Select as input</button>'+(r.source_url?'<a class="download" href="'+esc(r.source_url)+'" target="_blank" rel="noopener">Original source</a>':'')+(r.blend_path?'<a class="download" href="/files/'+esc(r.blend_path)+'">Download .blend</a>':'')+'</div>'+
 '<h3>Provenance</h3><p>'+esc(r.origin==='derived'?r.visual_representation:'Original source record. Model labels are predictions, not ground truth.')+'</p>'+(r.parent_ids?'<p><b>Parents:</b> '+r.parent_ids.map(x=>'<button class="chip parent-link" data-parent="'+esc(x)+'">'+esc(x)+'</button>').join('')+'</p><p><b>Ancestors:</b> '+esc((r.ancestor_ids||[]).join(' → '))+'</p>':'')+
 '<p><b>Analysis:</b> '+esc(r.group==='plot'?'Hellinger / PCA / K-means':r.analysis?.model_id||'openai/clip-vit-base-patch32')+'<br><b>Exploratory label:</b> '+esc(r.group==='text'?'NMF topic '+r.nmf_topic:r.predicted_label||'See vegetation analysis')+'<br><b>Licence:</b> '+esc(r.license||r.license_name||'See original parent attribution')+'</p>';
 $('detail-select').onclick=()=>{if(r.group==='plot'){state.plotIds.add(r.plot_id);renderPlotPicker();view('studio')}else toggle(r);$('details').close()};
 $('detail-body').querySelectorAll('[data-census]').forEach(b=>b.onclick=()=>{state.plotIds=new Set([b.dataset.census]);renderPlotPicker();$('details').close();view('studio')});
 $('detail-body').querySelectorAll('.parent-link').forEach(b=>b.onclick=()=>details(b.dataset.parent));
 if(!$('details').open)$('details').showModal();if(r.group==='model')meshViewer($('detail-mesh'),r.id);
 }catch(e){note(e.message,true)}
}
$('close-detail').onclick=()=>$('details').close();
$('details').onclick=e=>{if(e.target===$('details'))$('details').close()};
async function job(action,args,label,onDone){
 if(state.busy)return;state.busy=true;document.querySelectorAll('button').forEach(b=>b.disabled=true);note(label+'…');
 try{
  const start=await api('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Landscape-Client':'local'},body:JSON.stringify(args)});
  let j;
  do{await new Promise(r=>setTimeout(r,650));j=await api('/api/job?id='+start.job_id)}while(j.status==='running');
  if(j.status==='failed')throw Error(j.error);
  await onDone(j.result);await bootstrap();note(label+' completed.');
 }catch(e){note(e.message,true)}
 finally{state.busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false);selection()}
}
function outputsLinks(receipt){return ['blend','obj','drawing_svg'].filter(k=>receipt.outputs[k]).map(k=>'<a class="download" href="/files/'+esc(receipt.outputs[k])+'">Download '+({blend:'.blend',obj:'.obj',drawing_svg:'SVG drawing'}[k])+'</a>').join('')}
async function showResult(result){
 state.latest=result;const receipt=result.receipt;const registration=result.registration;const model=registration.records.find(r=>r.asset_type==='model');const drawing=registration.records.find(r=>r.asset_type==='drawing');
 $('studio-preview').className='panel';
 $('studio-preview').innerHTML='<p class="eyebrow">REGISTERED VERSION / ITERATION '+registration.iteration+'</p><h2>A new form in the archive.</h2><div class="tabs"><button id="show-model" class="active">3D model</button><button id="show-drawing">Contour drawing</button><button id="show-render">Rendered view</button></div><div id="result-view"></div>'+metrics(model||{})+'<div class="preview-actions"><button id="reuse-drawing" class="primary">Use drawing as next input</button><button id="reuse-model">Continue captured mesh</button>'+outputsLinks(receipt)+'</div><p class="hint">'+esc(receipt.run_id)+' · saved with parents, parameters and fresh model analysis</p>';
 function activate(id){['show-model','show-drawing','show-render'].forEach(k=>$(k).classList.toggle('active',k===id))}
 $('show-model').onclick=()=>{activate('show-model');$('result-view').innerHTML='<canvas id="result-mesh" aria-label="Generated 3D model"></canvas><p class="canvas-note">Drag to orbit · scroll to zoom · actual captured mesh</p>';if(model)meshViewer($('result-mesh'),model.id)};
 $('show-drawing').onclick=()=>{activate('show-drawing');$('result-view').innerHTML='<img class="preview-image" src="/files/'+esc(receipt.outputs.drawing_only_png||receipt.outputs.drawing_png)+'" alt="Contour drawing captured from current geometry">'};
 $('show-render').onclick=()=>{activate('show-render');$('result-view').innerHTML='<img class="preview-image" src="/files/'+esc(receipt.outputs.render)+'" alt="Blender render">'};
 function reuse(r){if(!r)return;if(r.asset_type==='model')state.selected.clear();state.selected.forEach((v,k)=>{if(v.modality==='image')state.selected.delete(k)});state.selected.set(r.id,r);selection();view('studio');note(r.asset_type==='model'?'Captured mesh selected. Only vertical scale can change; census and taxon focus are inherited.':'Drawing selected. Choose reference taxa and census inputs, then generate again.')}
 $('reuse-drawing').onclick=()=>reuse(drawing);$('reuse-model').onclick=()=>reuse(model);$('show-model').click();
 if(typeof updateHomeModel==='function')await updateHomeModel(result);
 const assetInfo=await api('/api/asset?id='+encodeURIComponent(model.id));showEvidence(assetInfo.manifest||{});await history();
}
function showEvidence(manifest){
 if(manifest.vegetation_design){showVegetationEvidence(manifest.vegetation_design);return;}
 const d=manifest.design_intent||{};$('evidence').classList.remove('hidden');
 const evidence=d.literal_evidence||[];
 $('evidence').innerHTML='<p class="eyebrow">EVIDENCE → INTERPRETATION</p><h2>Why this form?</h2>'+evidence.slice(0,9).map(e=>'<div class="evidence-item"><span class="tag">'+esc(e.intent)+'</span><blockquote>“'+esc(e.sentence)+'”</blockquote><small>'+esc(e.record_id)+' · '+esc(e.interpretation)+'</small></div>').join('')+
 (!evidence.length?'<p>No literal spatial terms were found. Inspect the separately recorded model suggestions.</p>':'')+'<h3>Authored operations</h3>'+ (d.authored_rules||[]).filter(r=>(d.intent_strengths||{})[r.intent]>.05).map(r=>'<p><b>'+esc(r.intent)+':</b> '+esc(r.spatial_operation)+'</p>').join('')+'<p class="hint">Source quotations, model inference and authored geometric rules are distinct. No geographic elevation is reconstructed.</p>';
}
$('generate').onclick=()=>{if(!selectedVisuals().length){note('Select visual parents in the archive first.',true);return}job('generate',{image_ids:selectedVisuals().map(r=>r.id),text_ids:selectedTexts().map(r=>r.id),relief:+$('relief').value,line_count:+$('lines').value,text_influence:+$('influence').value,...censusInputs()},'Generating in live Blender, analysing and registering',showResult)};
function scene(result){
 $('check-connection').textContent='● Blender connected';const objects=result.objects||[];
 $('object').innerHTML=objects.map(o=>'<option value="'+esc(o.name)+'">'+esc(o.name)+'</option>').join('')||'<option value="">Generate a scene first</option>';
 $('scene-info').innerHTML='<p class="eyebrow">ACTUAL LIVE STATE</p><h2>'+esc(result.scene_name||'Connected · no project scene yet')+'</h2><p><span class="tag">'+(result.changed_since_capture?'Uncaptured edits detected':'Matches last capture')+'</span></p><table><tr><th>Object</th><th>Position</th><th>Scale</th><th>Vertices</th></tr>'+objects.map(o=>'<tr><td>'+esc(o.name)+'</td><td>'+o.location.map(n=>n.toFixed(2)).join(', ')+'</td><td>'+o.scale.map(n=>n.toFixed(2)).join(', ')+'</td><td>'+o.vertices+'</td></tr>').join('')+'</table><details><summary>Scene evidence</summary><p class="hint">Fingerprint: '+esc(result.fingerprint||'No mesh applied')+'<br>Blender '+esc(result.blender_version)+'<br>MCP '+esc(result.mcp_protocol_version)+'</p></details><p class="hint">The original user scene remains separate. Capture stores the current project geometry as a new archive version.</p>';
}
function readScene(){job('read',{},'Reading running Blender',async r=>scene(r))}
$('check-connection').onclick=readScene;$('read-scene').onclick=readScene;
$('transform').onclick=()=>{if(!$('object').value){note('Read the scene and choose a project object first.',true);return}job('transform',{object_name:$('object').value,location_delta:[+$('dx').value,+$('dy').value,+$('dz').value],scale_factor:+$('scale').value,rotation_z:+$('rotation').value},'Editing the running scene',async r=>scene(r))};
$('capture').onclick=()=>job('capture',{label:$('capture-label').value},'Capturing, analysing and registering edits',async r=>{await showResult(r);view('studio')});
async function history(){
 const data=await api('/api/history');state.history=data.items;
 const choices=data.items.map((r,i)=>'<option value="'+esc(r.id)+'">Iteration '+r.iteration+' · '+esc(r.run_id)+'</option>').join('');
 ['compare-a','compare-b'].forEach(id=>{const old=$(id).value;$(id).innerHTML=choices;if(data.items.some(r=>r.id===old))$(id).value=old});
 if(data.items.length>1&&$('compare-a').value===$('compare-b').value)$('compare-b').selectedIndex=1;
 $('history').innerHTML=data.items.map(r=>'<article class="version-row"><img loading="lazy" src="'+esc(r.preview_url)+'" alt="Version preview"><div><p class="eyebrow">ITERATION '+r.iteration+'</p><h3>'+esc(r.run_id)+'</h3><small>'+r.geometry_measurements.vertex_count+' vertices · '+r.parent_ids.length+' direct parents · '+r.ancestor_ids.length+' ancestors</small></div><button data-inspect="'+esc(r.id)+'">Inspect lineage</button><button data-use="'+esc(r.id)+'">Use as input</button></article>').join('')||'<div class="empty">Generate the first version in the drawing studio.</div>';
 $('history').querySelectorAll('[data-inspect]').forEach(b=>b.onclick=()=>details(b.dataset.inspect));
 $('history').querySelectorAll('[data-use]').forEach(b=>b.onclick=()=>{const r=data.items.find(x=>x.id===b.dataset.use);state.selected.clear();state.selected.forEach((v,k)=>{if(v.modality==='image')state.selected.delete(k)});state.selected.set(r.id,r);selection();view('studio');note('Captured mesh selected. Adjust vertical scale and generate the next version.')});
}
$('refresh-history').onclick=history;
$('compare').onclick=async()=>{
 try{const rows=await Promise.all([$('compare-a').value,$('compare-b').value].map(id=>api('/api/asset?id='+encodeURIComponent(id))));
 $('comparison').innerHTML=rows.map((r,i)=>'<div class="panel"><p class="eyebrow">VERSION '+(i?'B':'A')+' / ITERATION '+r.iteration+'</p><img class="preview-image" src="/files/'+esc(r.path)+'" alt="Compared version">'+metrics(r)+'<p class="hint">'+esc(r.run_id)+'</p><p><b>Parent IDs:</b> '+esc(r.parent_ids.join(', '))+'</p></div>').join('');
 }catch(e){note(e.message,true)}
};
function renderAgentTrace(r){
 $('agent-result').innerHTML='<p class="eyebrow">ACTUAL LOCAL MODEL / '+esc(r.model)+'</p><h2>Plan → execution</h2><p>'+esc(r.plan.reason)+'</p><div class="metric-grid"><div><b>'+r.plan.relief+'</b><small>Vertical scale</small></div><div><b>'+r.plan.line_count+'</b><small>Selected taxa</small></div><div><b>'+r.plan.text_influence+'</b><small>Taxon emphasis</small></div></div><p>Search: <b>'+esc(r.plan.search_query)+'</b></p>'+r.tool_calls.map(c=>'<div class="trace"><b>'+esc(c.name)+'</b><small>'+esc(JSON.stringify(c.arguments))+'</small></div>').join('')+'<p class="hint">Raw model response and tool results are saved to results/agent_trace.json.</p>';}
$('run-agent').onclick=()=>job('agent',{brief:$('brief').value,origin:$('agent-origin').value,...censusInputs()},'Running local model and tools',async r=>{renderAgentTrace(r);await showResult(r.workflow_result)});
async function meshViewer(canvas,id,options={}){
 try{
 const mesh=await api('/api/mesh?id='+encodeURIComponent(id)),vs=mesh.vertices,fs=mesh.faces;
 const low=[0,1,2].map(k=>Math.min(...vs.map(v=>v[k]))),high=[0,1,2].map(k=>Math.max(...vs.map(v=>v[k])));
 const mid=low.map((v,k)=>(v+high[k])/2),span=Math.max(...high.map((v,k)=>v-low[k]),.001);
 let yaw=.45,pitch=.85,zoom=1.25,height=1,focus='',drag=null,painted=[];
 const baseColors=['#547c63','#98a660','#ad885b'];
 function draw(){
  if(!canvas.isConnected)return;const dpr=Math.min(devicePixelRatio||1,2),w=canvas.clientWidth||600,h=canvas.clientHeight||380;canvas.width=w*dpr;canvas.height=h*dpr;
  const ctx=canvas.getContext('2d');ctx.scale(dpr,dpr);ctx.fillStyle='#e8eee3';ctx.fillRect(0,0,w,h);
  const points=vs.map(v=>[(v[0]-mid[0])/span,(v[1]-mid[1])/span,(v[2]*height-mid[2])/span]);
  const projected=points.map(v=>{const x=v[0]*Math.cos(yaw)-v[1]*Math.sin(yaw),y=v[0]*Math.sin(yaw)+v[1]*Math.cos(yaw);return [x,y*Math.cos(pitch)-v[2]*Math.sin(pitch),y*Math.sin(pitch)+v[2]*Math.cos(pitch)]});
  const sorted=fs.map((f,i)=>({f,i,z:f.reduce((a,n)=>a+projected[n][2],0)/f.length})).sort((a,b)=>a.z-b.z);
  const scale=Math.min(w,h)*.84*zoom;painted=[];
  sorted.forEach(({f,i})=>{if(f.length<3)return;
   const plot=mesh.face_plots?.[i],p=typeof study!=='undefined'&&study?study.layers[options.layer||'Woody'].plots.find(p=>p.plot_id===plot):null;
   const a=points[f[0]],b=points[f[1]],c=points[f[2]],u=b.map((n,k)=>n-a[k]),v=c.map((n,k)=>n-a[k]);
   const normal=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]],len=Math.hypot(...normal)||1;
   const light=.4+.6*Math.abs((normal[0]*.35-normal[1]*.4+normal[2]*.8)/len),selected=focus&&plot===focus;
   ctx.fillStyle=selected?'#d2a449':(focus?'#d1dacb':baseColors[(p?.cluster||1)-1]);
   ctx.globalAlpha=focus&&!selected ? 0.32 : 1;
   const polygon=f.map(n=>[w/2+projected[n][0]*scale,h/2-projected[n][1]*scale]);
   ctx.beginPath();polygon.forEach((p,j)=>j?ctx.lineTo(...p):ctx.moveTo(...p));ctx.closePath();ctx.fill();
   ctx.fillStyle='rgba(17,43,29,'+((1-light)*.35)+')';ctx.fill();ctx.strokeStyle=selected?'#75581f':'#2c513832';ctx.lineWidth=selected?1.2:.5;ctx.stroke();
   painted.push({polygon,plot});
  });ctx.globalAlpha=1;
  ctx.fillStyle='#3b574a';ctx.font='14px system-ui';ctx.fillText(focus||'All model plots',18,26);
  ctx.fillStyle='#6f7f72';ctx.font='13px system-ui';ctx.fillText('Actual OBJ · '+vs.length+' vertices',18,h-16);
 }
 function inside(p,polygon){let hit=false;for(let i=0,j=polygon.length-1;i<polygon.length;j=i++){const a=polygon[i],b=polygon[j];if((a[1]>p[1])!==(b[1]>p[1])&&p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0])hit=!hit}return hit}
 canvas.onpointerdown=e=>{drag={x:e.clientX,y:e.clientY,startX:e.clientX,startY:e.clientY};canvas.setPointerCapture(e.pointerId)};
 canvas.onpointermove=e=>{if(!drag)return;yaw+=(e.clientX-drag.x)*.008;pitch=Math.max(-1.4,Math.min(1.4,pitch+(e.clientY-drag.y)*.008));drag.x=e.clientX;drag.y=e.clientY;requestAnimationFrame(draw)};
 canvas.onpointerup=e=>{if(drag&&Math.hypot(e.clientX-drag.startX,e.clientY-drag.startY)<5){const box=canvas.getBoundingClientRect(),point=[e.clientX-box.left,e.clientY-box.top];const hit=[...painted].reverse().find(r=>r.plot&&inside(point,r.polygon));if(hit){focus=hit.plot;draw();options.onSelect?.(hit.plot)}}drag=null};
 canvas.onpointercancel=()=>drag=null;
 canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.3,Math.min(4,zoom*Math.exp(-e.deltaY*.001)));draw()};
 const observer=new ResizeObserver(()=>{if(canvas.isConnected)draw();else observer.disconnect()});observer.observe(canvas);draw();
 return {dispose(){observer.disconnect()},setFocus(value){focus=value;draw()},setHeight(value){height=value;draw()},reset(){yaw=.45;pitch=.85;zoom=1.25;height=1;focus='';draw()}};
 }catch(e){canvas.insertAdjacentHTML('afterend','<p>'+esc(e.message)+'</p>')}
}

bootstrap().then(async()=>{await loadStudy();const saved=await api('/api/latest');if(saved){await showResult(saved);const p=saved.receipt.parameters;state.plotIds=new Set(p.plot_ids);$('studio-layer').value=p.layer;$('studio-metric').value=p.metric;for(const [id,key] of [['relief','relief'],['lines','line_count'],['influence','text_influence']]){$(id).value=p[key];$(id+'-value').value=p[key]}for(const id of [...saved.receipt.selection.image_ids,...saved.receipt.selection.text_ids]){const rec=await api('/api/asset?id='+encodeURIComponent(id));state.selected.set(id,rec)}renderPlotPicker();selection()}const trace=await api('/api/agent-trace');if(trace)renderAgentTrace(trace);await search();view('study')}).catch(e=>note(e.message,true));selection();

function censusLinks(r){if(!study||!r.species)return '';const found=study.layers.Woody.plots.filter(p=>p.species_rows.some(s=>s.species===r.species));return '<h3>Census relationship</h3><p>'+ (found.length?'Exact source-name match in '+found.length+' published plots.':'No exact source-name match in this transect; this record is regional reference context.')+'</p>'+found.map(p=>'<button class="chip" data-census="'+esc(p.plot_id)+'">'+p.elevation_m+' m · '+esc(p.plot_id)+'</button>').join('')}
