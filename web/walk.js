var walkData,walkState={index:9,species:'',timer:null},walkMode='walk';
function walkModeView(mode){
 walkMode=mode;const show=mode==='walk';$('field-walk').classList.toggle('hidden',!show);$('walk-detail-area').classList.toggle('hidden',!show);$('home-model-panel').classList.toggle('hidden',show);
 ['walk','model'].forEach(m=>{$('mode-'+m).classList.toggle('active',m===mode);$('mode-'+m).setAttribute('aria-pressed',String(m===mode))});if(!show)stopWalk();
}
function stopWalk(){if(walkState.timer){clearInterval(walkState.timer);walkState.timer=null}if($('walk-play')){$('walk-play').textContent='Play transect';$('walk-play').setAttribute('aria-pressed','false')}}
function walkPlot(){return study.layers.Woody.plots[walkState.index]}
function taxonOptions(filter=''){
 const taxa=study.layers.Woody.species.filter(s=>s.toLowerCase().includes(filter.toLowerCase()));
 $('walk-taxon').innerHTML='<option value="">Leading taxa at this stop</option>'+taxa.map(s=>'<option value="'+esc(s)+'">'+esc(s)+'</option>').join('');
 if(taxa.includes(walkState.species))$('walk-taxon').value=walkState.species;
}
async function loadWalk(){
 walkData=await api('/api/walk');taxonOptions();renderWalk();
 $('mode-walk').onclick=()=>walkModeView('walk');$('mode-model').onclick=()=>walkModeView('model');
 $('walk-elevation-slider').oninput=()=>{stopWalk();walkState.index=+$('walk-elevation-slider').value;renderWalk()};
 $('walk-prev').onclick=()=>{stopWalk();walkState.index=Math.max(0,walkState.index-1);renderWalk()};
 $('walk-next').onclick=()=>{stopWalk();walkState.index=Math.min(18,walkState.index+1);renderWalk()};
 $('walk-play').onclick=()=>{
  if(walkState.timer){stopWalk();return}if(walkState.index===18)walkState.index=0;
  $('walk-play').textContent='Pause walk';$('walk-play').setAttribute('aria-pressed','true');
  walkState.timer=setInterval(()=>{if(walkState.index>=18){stopWalk();return}walkState.index++;renderWalk()},1750);renderWalk();
 };
 $('walk-search').oninput=()=>taxonOptions($('walk-search').value);
 $('walk-search').onkeydown=e=>{if(e.key==='Enter'){const opts=$('walk-taxon').options;if(opts.length>1)followPlant(opts[1].value)}};
 $('walk-taxon').onchange=()=>{stopWalk();walkState.species=$('walk-taxon').value;renderWalk()};
 $('walk-leading').onclick=()=>{stopWalk();walkState.species='';$('walk-search').value='';taxonOptions();renderWalk()};
 $('walk-rhododendron').onclick=()=>followPlant('Rhododendron neriiflorum',true);
 $('walk-to-studio').onclick=useWalkInStudio;
 const audio=$('walk-audio');audio.volume=.65;
 $('walk-volume').oninput=()=>audio.volume=+$('walk-volume').value;
 $('walk-sound').onclick=async()=>{stopWalk();if(!audio.paused){audio.pause();return}try{await audio.play()}catch(e){$('walk-audio-status').value='Playback unavailable · download the WAV file'}};
 audio.onplay=()=>{$('walk-sound').textContent='Pause melody';$('walk-sound').setAttribute('aria-pressed','true');$('walk-audio-status').value='Playing synthesized data'};
 audio.onpause=()=>{$('walk-sound').textContent='Play data melody';$('walk-sound').setAttribute('aria-pressed','false')};
 audio.onended=()=>{$('walk-audio-status').value='Finished · play again'};
 document.addEventListener('visibilitychange',()=>{if(document.hidden)stopWalk()});
}
function followPlant(species,jump=false){
 stopWalk();walkState.species=species;$('walk-search').value='';taxonOptions();
 if(jump){const index=study.layers.Woody.plots.findIndex(p=>p.species_rows.some(r=>r.species===species));if(index>=0)walkState.index=index}
 walkModeView('walk');view('study');renderWalk();$('walk-passport').scrollIntoView({behavior:'smooth',block:'center'});
}
function glyph(row,x,base,selected=false){
 const h=36+2.4*row.riv,width=8+3*Math.sqrt(row.relative_abundance),pairs=Math.min(5,1+Math.floor(row.relative_dominance/15));
 let branches='';for(let j=0;j<pairs;j++){const y=base-h*(j+1)/(pairs+1);for(const sign of [-1,1])branches+='<path d="M'+x+' '+y+' Q'+(x+sign*width*1.8)+' '+(y-14)+' '+x+' '+(y-28)+'"/>'}
 const words=row.species.split(' ');return '<g class="plant-glyph '+(selected?'selected':'')+'" role="button" tabindex="0" data-taxon="'+esc(row.species)+'" aria-label="Inspect '+esc(row.species)+', RIV '+row.riv.toFixed(2)+' percent"><title>'+esc(row.species)+' · '+row.abundance+' stems · RIV '+row.riv.toFixed(2)+'%</title><rect x="'+(x-70)+'" y="48" width="140" height="325" rx="14" class="glyph-hit"/><g class="glyph-form"><path d="M'+x+' '+base+' V'+(base-h)+'"/>'+branches+'<circle cx="'+x+'" cy="'+(base-h)+'" r="5"/></g><text x="'+x+'" y="329" text-anchor="middle" class="glyph-name">'+esc(words[0])+'</text><text x="'+x+'" y="350" text-anchor="middle" class="glyph-name">'+esc(words.slice(1).join(' '))+'</text><text x="'+x+'" y="376" text-anchor="middle" class="glyph-value">'+row.riv.toFixed(2)+'% RIV · '+row.abundance+' stems</text></g>';
}
function renderWalk(){
 const p=walkPlot(),score=walkData.plots.find(s=>s.plot_id===p.plot_id);$('walk-elevation').textContent=Math.round(p.elevation_m).toLocaleString();$('walk-stop').textContent=p.plot_id+' · 2013 WOODY CENSUS';$('walk-stop-count').value=(walkState.index+1)+' / 19';$('walk-elevation-slider').value=walkState.index;
 $('walk-prev').disabled=walkState.index===0;$('walk-next').disabled=walkState.index===18;
 let rows=p.species_rows.slice(0,6);const chosen=p.species_rows.find(r=>r.species===walkState.species);
 if(chosen&&!rows.some(r=>r.species===chosen.species))rows=[...rows.slice(0,5),chosen];
 const ridge='<path d="M0 300 Q100 260 210 278 T430 265 T650 295 T850 270 T1000 283 V405 H0Z" fill="#204238"/><path d="M0 302 Q100 262 210 280 T430 267 T650 297 T850 272 T1000 285" fill="none" stroke="#527b5d" stroke-width="1"/>';
 $('walk-grove').innerHTML='<svg viewBox="0 0 1000 408" role="group" aria-label="Six named plant data glyphs for this survey plot">'+ridge+rows.map((r,i)=>glyph(r,82+i*167,290,r.species===walkState.species)).join('')+'</svg>';
 $('walk-grove').querySelectorAll('[data-taxon]').forEach(g=>{g.onclick=()=>{stopWalk();walkState.species=g.dataset.taxon;taxonOptions();renderWalk()};g.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();g.onclick()}}});
 const absent=walkState.species&&!chosen;$('walk-empty').classList.toggle('hidden',!absent);$('walk-empty').textContent=absent?walkState.species+' was not recorded in this sampled stratum at this stop. Other leading taxa remain visible.':'';
 $('walk-plot-facts').innerHTML=[['Source taxon labels',p.taxon_richness],['Recorded woody stems',p.stem_count],['Shannon diversity',p.shannon.toFixed(2)],['Exploratory group',p.cluster]].map(([label,value])=>'<div><b>'+value+'</b><span>'+label+'</span></div>').join('');
 // Do not interrupt a playing score if the user merely selects a taxon.
 if($('walk-audio').dataset.plot!==p.plot_id){$('walk-audio').pause();$('walk-audio').src='/files/'+score.outputs.audio;$('walk-audio').dataset.plot=p.plot_id;$('walk-audio').load();$('walk-audio-status').value='Ready · '+score.audio_duration_s.toFixed(1)+' seconds'}
 $('walk-notation-preview').innerHTML='<img loading="lazy" src="/files/'+esc(score.outputs.drawing_png)+'" alt="Generated botanical score for '+esc(p.plot_id)+'"><small>Original drawing and '+score.audio_duration_s.toFixed(1)+'-second melody from this plot.</small>';
 $('walk-downloads').innerHTML='<a class="download" href="/files/'+esc(score.outputs.drawing_svg)+'" download>Download field card</a><a class="download" href="/files/'+esc(score.outputs.audio)+'" download>Download data melody</a>';
 renderPassport();
}
function renderPassport(){
 const name=walkState.species||walkPlot().dominant_species,all=study.layers.Woody.plots,records=all.map(p=>({p,r:p.species_rows.find(r=>r.species===name)})),present=records.filter(x=>x.r),ref=walkData.references[name]||{photos:[],texts:[]},current=records[walkState.index].r;
 const peak=present.reduce((a,b)=>a.r.riv>b.r.riv?a:b),family=ref.texts[0]?.family||ref.photos[0]?.family;
 $('walk-passport').innerHTML='<div class="passport-heading"><div><span class="tag">'+(walkState.species?'Selected source taxon':'Leading taxon at this stop')+'</span><h3><i>'+esc(name)+'</i></h3>'+(family?'<p>'+esc(family)+' · source taxonomy</p>':'')+'</div><div class="passport-number"><b>'+present.length+'</b><span>of 19 survey plots</span></div></div><div class="passport-evidence"><div><p><b>This stop:</b> '+(current?current.abundance+' stems · RIV '+current.riv.toFixed(2)+'%':'Not recorded in this sampled stratum')+'</p><p><b>Recorded elevation range:</b> '+present[0].p.elevation_m+'–'+present.at(-1).p.elevation_m+' m</p><p><b>Highest recorded RIV:</b> '+peak.r.riv.toFixed(2)+'% at '+peak.p.elevation_m+' m</p>'+(ref.texts[0]?'<button id="walk-source-text">Inspect source taxonomy</button>':'<p class="hint">No exact name match in the text reference catalogue.</p>')+'</div>'+(ref.photos[0]?'<button class="passport-photo" id="walk-source-photo"><img src="/files/'+esc(ref.photos[0].path)+'" alt="Regional reference of '+esc(name)+'"><span>Regional reference photo · '+esc(ref.photos[0].creator||'source creator')+'</span></button>':'<div class="passport-no-photo">No exact photo-name match in the regional archive.<br><small>The census record remains available.</small></div>')+'</div><p class="hint">Reference photos were taken at different dates and locations from these plots. Exact source-name matching does not resolve synonyms.</p>';
 if(ref.texts[0])$('walk-source-text').onclick=()=>details(ref.texts[0].id);if(ref.photos[0])$('walk-source-photo').onclick=()=>details(ref.photos[0].id);
 const max=Math.max(...present.map(x=>x.r.riv),1);let bars='';
 records.forEach(({p,r},i)=>{const x=30+i*31,h=(r?.riv||0)/max*95;bars+='<g tabindex="0" role="button" data-stop="'+i+'" aria-label="Visit '+p.plot_id+', '+p.elevation_m+' metres, RIV '+(r?.riv||0).toFixed(2)+' percent"><title>'+esc(p.plot_id)+' · '+p.elevation_m+' m · '+(r?.riv||0).toFixed(2)+'%</title><rect x="'+(x-8)+'" y="20" width="23" height="125" fill="transparent"/><rect x="'+x+'" y="'+(125-h)+'" width="10" height="'+Math.max(h,2)+'" rx="3" fill="'+(i===walkState.index?'#bf9145':r?'#557d59':'#d9e2d1')+'"/>'+(i===walkState.index?'<circle cx="'+(x+5)+'" cy="147" r="4" fill="#bf9145"/>':'')+'</g>'});
 $('walk-trail').innerHTML='<p class="eyebrow">FOLLOW THIS TAXON ACROSS THE TRANSECT</p><svg viewBox="0 0 650 185" aria-label="Relative importance at each of nineteen surveyed plots">'+bars+'<text x="24" y="177" fill="#6a7b6e" font-size="14">1498 m</text><text x="546" y="177" fill="#6a7b6e" font-size="14">3204 m</text><text x="20" y="18" fill="#6a7b6e" font-size="13">'+max.toFixed(1)+'% RIV</text></svg><p class="hint">Nineteen sampled plots in elevation order, equally spaced for comparison. Click a stop to visit it. Zero means not recorded in that plot’s woody stratum.</p>';
 $('walk-trail').querySelectorAll('[data-stop]').forEach(g=>{g.onclick=()=>{stopWalk();walkState.index=+g.dataset.stop;walkState.species=name;taxonOptions();renderWalk()};g.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();g.onclick()}}});
}
async function useWalkInStudio(){
 stopWalk();const plot=walkPlot(),score=walkData.plots.find(s=>s.plot_id===plot.plot_id);
 try{const drawing=await api('/api/asset?id='+encodeURIComponent(score.drawing_id));state.selected.clear();state.selected.set(drawing.id,drawing);
 const text=walkData.references[walkState.species]?.texts?.[0];if(text){const record=await api('/api/asset?id='+encodeURIComponent(text.id));state.selected.set(record.id,record)}
 const all=study.layers.Woody.plots;state.plotIds=new Set(all.slice(Math.max(0,walkState.index-1),Math.min(all.length,walkState.index+2)).map(p=>p.plot_id));
 $('studio-layer').value='Woody';$('studio-metric').value='riv';$('lines').value=12;$('lines-value').value=12;renderPlotPicker();selection();view('studio');note('Field card selected as a generated visual reference. The census selection includes this stop and adjacent sampled plots.');
 }catch(e){note(e.message,true)}
}
