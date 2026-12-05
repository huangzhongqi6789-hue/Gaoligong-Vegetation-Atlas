var study;
const groupColors=['#426a51','#9aaa59','#b58b57'];
function censusInputs(){return {plot_ids:[...state.plotIds],layer:$('studio-layer').value,metric:$('studio-metric').value}}
function renderPlotPicker(){
 const plots=study.layers[$('studio-layer').value].plots;
 $('plot-picker').innerHTML='<p class="eyebrow" style="margin-top:20px">SURVEY PLOTS · SELECT UP TO 6</p><div class="plot-picker">'+plots.map(p=>'<label><input type="checkbox" value="'+esc(p.plot_id)+'" '+(state.plotIds.has(p.plot_id)?'checked':'')+'>'+p.elevation_m+' m <small>'+esc(p.plot_id)+'</small></label>').join('')+'</div>';
 $('plot-picker').querySelectorAll('input').forEach(c=>c.onchange=()=>{if(c.checked&&state.plotIds.size>=6){c.checked=false;note('Choose up to six plots for a readable section.',true);return}if(c.checked)state.plotIds.add(c.value);else state.plotIds.delete(c.value)});
}
async function loadStudy(){
 study=await api('/api/study');const plots=study.layers.Woody.plots;
 state.plotIds=new Set([plots[0].plot_id,plots[Math.floor(plots.length/2)].plot_id,plots.at(-1).plot_id]);
 $('study-summary').innerHTML='<div class="study-metrics"><div><b>19</b><span>Published survey plots</span></div><div><b>1,498–3,204 m</b><span>Recorded elevation range</span></div><div><b>211</b><span>Source taxon labels · all strata</span></div><div><b>2013</b><span>First census year</span></div></div>';
 const c=study.collection;
 $('scope-note').innerHTML='<h2>Keep the evidence at its own scale.</h2><div class="rule-grid"><div><b>The core census</b><p>537 plot–taxon records in the all-woody stratum. Tree and shrub/sapling strata are overlapping DBH subsets, not additional independent individuals.</p></div><div><b>Regional reference archives</b><p>500 unique photos from '+c.photo_observation_ids+' observations; 500 regional checklist taxon records. '+c.exact_photo_species_matches_to_survey+' photo taxon names and '+c.checklist_species_matches_to_survey+' checklist names exactly match census labels. Unmatched references are retained as regional context.</p></div></div><p class="hint">Photos are bounded by 25.2–25.5° N, 98.6–99.0° E and have different dates from the census. Photo frequency is not used to estimate abundance or vegetation cover. Taxon texts serialize source fields; they are not 500 ecological articles.</p>';
 renderMap(plots);renderPlotPicker();renderAnalysis();
 $('study-analyse').onclick=()=>view('analysis');
 $('analysis-layer').onchange=renderAnalysis;
 ['elev-low','elev-high'].forEach(id=>$(id).oninput=()=>{ $('elev-low-label').value=$('elev-low').value+' m';$('elev-high-label').value=$('elev-high').value+' m';renderAnalysis()});
 $('studio-layer').onchange=renderPlotPicker;
 if(typeof loadWalk==='function')await loadWalk();
}
function renderMap(plots){
 const w=640,h=300,xs=plots.map(p=>p.longitude),ys=plots.map(p=>p.latitude);const lowX=Math.min(...xs),highX=Math.max(...xs),lowY=Math.min(...ys),highY=Math.max(...ys);
 const x=v=>60+520*(v-lowX)/(highX-lowX||1),y=v=>245-190*(v-lowY)/(highY-lowY||1);
 $('study-map').innerHTML='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="Locations of 19 published survey plots"><rect x="55" y="40" width="540" height="220" fill="#edf0e4"/><path d="M55 40V260H595" fill="none" stroke="#b8c7ac"/>'+plots.map(p=>'<circle class="plot-point" data-plot="'+esc(p.plot_id)+'" cx="'+x(p.longitude)+'" cy="'+y(p.latitude)+'" r="6" fill="'+groupColors[p.cluster-1]+'"><title>'+esc(p.plot_id)+' · '+p.elevation_m+' m</title></circle>').join('')+'<text x="60" y="283">'+lowX.toFixed(3)+'° E</text><text x="520" y="283">'+highX.toFixed(3)+'° E</text><text x="5" y="45">'+highY.toFixed(3)+'° N</text><text x="5" y="248">'+lowY.toFixed(3)+'° N</text></svg>';
 $('study-map').querySelectorAll('[data-plot]').forEach(dot=>dot.onclick=()=>{view('analysis');$('plot-focus').value=dot.dataset.plot;renderPlotSummary()});
}
function renderAnalysis(){
 const layer=$('analysis-layer').value;const data=study.layers[layer];const low=+$('elev-low').value,high=+$('elev-high').value;const plots=data.plots.filter(p=>p.elevation_m>=low&&p.elevation_m<=high);
 const taxa=new Set(plots.flatMap(p=>p.species_rows.map(r=>r.species))),stems=plots.reduce((n,p)=>n+p.stem_count,0);
 $('analysis-stats').innerHTML='<div class="study-metrics"><div><b>'+plots.length+'</b><span>Plots in elevation window</span></div><div><b>'+taxa.size+'</b><span>Distinct source taxon labels</span></div><div><b>'+stems.toLocaleString()+'</b><span>Recorded stems · selected stratum</span></div><div><b>'+study.collection.richness_elevation_spearman_rho.toFixed(3)+'</b><span>All-woody richness/elevation ρ · full transect</span></div></div>';
 if(!plots.length){['richness-chart','pca-chart','community-matrix','plot-summary'].forEach(id=>$(id).innerHTML='<p>No survey plots in this elevation window.</p>');$('plot-focus').innerHTML='';return}
 const svg=(content)=>'<svg viewBox="0 0 600 300" role="img">'+content+'</svg>';
 const maxR=Math.max(...data.plots.map(p=>p.taxon_richness))*1.15;
 const x=e=>55+(e-1498)/(3204-1498)*510,y=n=>245-n/maxR*195;
 let base='<path d="M55 35V245H565" fill="none" stroke="#b8c7ac"/><text x="55" y="280">1498 m</text><text x="500" y="280">3204 m</text><text x="8" y="42">'+Math.round(maxR)+'</text><text x="25" y="248">0</text><polyline points="'+plots.map(p=>x(p.elevation_m)+','+y(p.taxon_richness)).join(' ')+'" fill="none" stroke="#9cae8f"/>';
 base+=plots.map(p=>'<circle data-plot="'+esc(p.plot_id)+'" cx="'+x(p.elevation_m)+'" cy="'+y(p.taxon_richness)+'" r="6" fill="'+groupColors[p.cluster-1]+'"><title>'+esc(p.plot_id)+' · '+p.elevation_m+' m · '+p.taxon_richness+' labels</title></circle>').join('');
 $('richness-chart').innerHTML=svg(base);
 const all=data.plots,xx=all.map(p=>p.pc1),yy=all.map(p=>p.pc2),minx=Math.min(...xx),rangex=Math.max(...xx)-minx||1,miny=Math.min(...yy),rangey=Math.max(...yy)-miny||1;
 $('pca-chart').innerHTML=svg('<path d="M55 35V245H565" fill="none" stroke="#b8c7ac"/>'+plots.map(p=>'<circle data-plot="'+esc(p.plot_id)+'" cx="'+(65+(p.pc1-minx)/rangex*490)+'" cy="'+(235-(p.pc2-miny)/rangey*190)+'" r="7" fill="'+groupColors[p.cluster-1]+'"><title>'+esc(p.plot_id)+' · exploratory group '+p.cluster+'</title></circle>').join('')+'<text x="255" y="280">PC1</text><text x="10" y="25">PC2</text>');
 $('pca-note').textContent='Hellinger relative abundance; PCA explains '+(100*data.pca_variance[0]).toFixed(1)+'% + '+(100*data.pca_variance[1]).toFixed(1)+'%. K-means k=3, silhouette '+data.silhouette.toFixed(3)+'. Colors mark exploratory groups, not verified forest types.';
 const totals={};plots.forEach(p=>p.species_rows.forEach(r=>totals[r.species]=(totals[r.species]||0)+r.riv));const leading=Object.keys(totals).sort((a,b)=>totals[b]-totals[a]).slice(0,12);
 $('community-matrix').innerHTML='<div class="matrix-scroll"><table><tr><th>Taxon / RIV (%)</th>'+plots.map(p=>'<th title="'+esc(p.plot_id)+'">'+p.elevation_m+' m</th>').join('')+'</tr>'+leading.map(s=>'<tr><th><i>'+esc(s)+'</i></th>'+plots.map(p=>{const v=p.species_rows.find(r=>r.species===s)?.riv||0;return '<td style="background:rgba(65,111,66,'+(Math.min(v/40,.9))+')" title="'+esc(s)+' · '+esc(p.plot_id)+' · '+v.toFixed(2)+'%">'+(v?v.toFixed(1):'—')+'</td>'}).join('')+'</tr>').join('')+'</table></div>';
 const prev=$('plot-focus').value;$('plot-focus').innerHTML=plots.map(p=>'<option value="'+esc(p.plot_id)+'">'+esc(p.plot_id)+' · '+p.elevation_m+' m</option>').join('');if(plots.some(p=>p.plot_id===prev))$('plot-focus').value=prev;
 $('plot-focus').onchange=renderPlotSummary;renderPlotSummary();
 ['richness-chart','pca-chart'].forEach(id=>$(id).querySelectorAll('[data-plot]').forEach(dot=>dot.onclick=()=>{$('plot-focus').value=dot.dataset.plot;renderPlotSummary();$('plot-summary').scrollIntoView({behavior:'smooth',block:'center'})}));
}
function renderPlotSummary(){
 const p=study.layers[$('analysis-layer').value].plots.find(p=>p.plot_id===$('plot-focus').value);if(!p)return;
 $('plot-summary').innerHTML='<h2 style="margin-top:20px">'+esc(p.plot_id)+' · '+p.elevation_m+' m</h2><div class="metric-grid"><div><b>'+p.taxon_richness+'</b><small>Source taxon labels</small></div><div><b>'+Math.round(p.stem_density_ha).toLocaleString()+'</b><small>Woody stems / ha · this stratum</small></div><div><b>'+p.shannon.toFixed(2)+'</b><small>Shannon index · natural logarithm</small></div></div><p class="hint">Basal area '+p.basal_area_m2_ha.toFixed(2)+' m²/ha · census '+p.year+' · area '+p.area_m2+' m²</p><table><tr><th>Leading taxon</th><th>Stems</th><th>RA %</th><th>BA m²/ha</th><th>RIV %</th></tr>'+p.species_rows.slice(0,10).map(r=>'<tr><td><i>'+esc(r.species)+'</i></td><td>'+r.abundance+'</td><td>'+r.relative_abundance.toFixed(2)+'</td><td>'+r.basal_area_m2_ha.toFixed(2)+'</td><td>'+r.riv.toFixed(2)+'</td></tr>').join('')+'</table><button id="use-survey-plot" class="primary" style="margin-top:20px">Use this plot in section studio</button>';
 $('use-survey-plot').onclick=()=>{if(!state.plotIds.has(p.plot_id)&&state.plotIds.size>=6){note('Remove a plot in the studio before adding another.',true);return}state.plotIds.add(p.plot_id);$('studio-layer').value=$('analysis-layer').value;renderPlotPicker();view('studio')};
}
function showVegetationEvidence(d){
 $('evidence').classList.remove('hidden');
 $('evidence').innerHTML='<p class="eyebrow">CENSUS EVIDENCE → DESIGN</p><h2>What does the section represent?</h2><p class="hint">These rules describe the initial numeric construction. Manual mesh edits are design changes; retained census values remain source provenance rather than new measurements of the edited form.</p><p><b>Metric:</b> '+esc(d.metric)+' · <b>Stratum:</b> '+esc(d.layer)+' · <b>Survey:</b> '+d.year+'</p><p>'+esc(d.height_rule)+'</p><p>'+esc(d.x_rule)+'</p><p>'+esc(d.y_rule)+'</p><p>'+esc(d.reference_rule)+'</p>'+(d.continuation?'<p class="tag">'+esc(d.continuation_note)+'</p>':'')+'<div class="matrix-scroll"><table><tr><th>Source taxon</th>'+d.plots.map(p=>'<th>'+esc(p.plot_id)+'<br>'+p.elevation_m+' m</th>').join('')+'</tr>'+d.species.map((s,i)=>'<tr><td><i>'+esc(s)+'</i></td>'+d.data_values[i].map(v=>'<td>'+Number(v).toFixed(2)+'</td>').join('')+'</tr>').join('')+'</table></div><p class="hint">Source: <a href="'+esc(d.source_doi)+'" target="_blank">BEST published census</a>. Values are retained as measured records. No species presence, tree height or elevation is predicted from reference photographs.</p>';
}

var homeViewer,homeModel;
async function updateHomeModel(result){
 const receipt=result.receipt,model=result.registration.records.find(r=>r.asset_type==='model');if(!model)return;
 homeModel=model;const d=receipt.vegetation_design,layer=d.layer;
 const select=$('home-model-plot');select.innerHTML='<option value="">All model plots</option>'+d.plots.map(p=>'<option value="'+esc(p.plot_id)+'">'+p.elevation_m+' m · '+esc(p.plot_id)+'</option>').join('');
 $('home-height-key').innerHTML='<b>Z</b> '+esc({riv:'Relative importance (%)',relative_abundance:'Relative abundance (%)',basal_area_m2_ha:'Basal area (m²/ha)'}[d.metric]);
 $('home-height').value=1;$('home-height-value').value='1.0×';
 $('home-model-version').textContent='Saved version '+receipt.run_id+' · '+d.plots.length+' plots · '+d.species.length+' taxa · '+layer;
 function report(id){
  const p=study.layers[layer].plots.find(p=>p.plot_id===id);
  $('home-model-data').innerHTML=p?'<p class="eyebrow">SELECTED SURVEY PLOT</p><h3>'+esc(p.plot_id)+' · '+p.elevation_m+' m</h3><div class="home-plot-metrics"><div><b>'+p.taxon_richness+'</b><span>Source taxon labels</span></div><div><b>'+p.stem_count+'</b><span>Recorded stems</span></div><div><b>'+p.shannon.toFixed(2)+'</b><span>Shannon diversity</span></div></div><p>Leading taxon: <i>'+esc(p.dominant_species)+'</i></p><button id="home-open-analysis">View this plot analysis</button>':'<h3>Read the model through its data.</h3><p>Select a plot or click a group in the model. Its original census figures appear here.</p>';
  if(p)$('home-open-analysis').onclick=()=>{$('analysis-layer').value=layer;$('elev-low').value=1498;$('elev-high').value=3204;renderAnalysis();$('plot-focus').value=p.plot_id;renderPlotSummary();view('analysis')};
 }
 homeViewer?.dispose?.();homeViewer=await meshViewer($('home-mesh'),model.id,{layer,onSelect:id=>{select.value=id;report(id)}});
 select.onchange=()=>{homeViewer?.setFocus(select.value);report(select.value)};
 $('home-height').oninput=()=>{$('home-height-value').value=Number($('home-height').value).toFixed(1)+'×';homeViewer?.setHeight(+$('home-height').value)};
 $('home-reset').onclick=()=>{select.value='';$('home-height').value=1;$('home-height-value').value='1.0×';homeViewer?.reset();report('')};
 $('model-taxon-rows').innerHTML='<p class="eyebrow">SOURCE TAXON ROWS · Y ORDER</p><div class="model-taxon-list">'+d.species.map((s,i)=>'<button data-follow-taxon="'+esc(s)+'"><small>'+String(i+1).padStart(2,'0')+'</small><i>'+esc(s)+'</i></button>').join('')+'</div><p class="hint">Names follow the saved model’s original row order. Choose a taxon to open its census passport; manual mesh edits retain these source identities as provenance.</p>';
 $('model-taxon-rows').querySelectorAll('[data-follow-taxon]').forEach(b=>b.onclick=()=>followPlant(b.dataset.followTaxon));
 $('home-open-studio').onclick=()=>view('studio');$('home-inspect').onclick=()=>details(model.id);report('');
}
