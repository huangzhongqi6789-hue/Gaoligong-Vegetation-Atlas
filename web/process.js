// Fresh recomputation is independent from saved examples and live Blender.
async function refreshProcessHealth(){
 try{
  const h=await api('/api/health');
  $('process-health').textContent='Web server: running · Blender: '+h.blender.status+'. Saved model examples do not confirm a live connection.';
 }catch(e){$('process-health').textContent='Server unavailable. Open Open_Vegetation_Website.command, then reload this page.'}
}
async function initProcess(){
 try{
  const data=await api('/api/study');
  $('process-plot').innerHTML=data.layers.Woody.plots.map(p=>'<option value="'+esc(p.plot_id)+'">'+esc(p.plot_id)+' · '+p.elevation_m+' m</option>').join('');
 }catch(e){$('process-health').textContent=e.message}
}
$('process-check').onclick=refreshProcessHealth;
$('process-run').onclick=()=>job('recompute',{plot_id:$('process-plot').value,layer:$('process-layer').value},'Recomputing raw census rows, drawing and sound',async r=>{
 const p=r.plot;
 $('process-output').innerHTML='<p class="eyebrow">FRESH PROCESS OUTPUT</p><h2>'+esc(p.plot_id)+' · '+esc(p.layer)+' · '+p.elevation_m+' m</h2><p>'+p.taxon_richness+' source taxon labels · '+p.stem_count+' stems · Shannon '+p.shannon.toFixed(3)+'</p><p>Generated '+esc(r.created_at_utc)+' · Run '+esc(r.run_id)+'</p><img class="preview-image" src="/files/'+esc(r.outputs.drawing_png)+'" alt="Fresh botanical data notation"><audio controls src="/files/'+esc(r.outputs.audio)+'"></audio><p>Data sonification; synthesized from census numbers.</p><p>'+[['drawing_svg','SVG drawing'],['audio','WAV sound'],['manifest','Run evidence JSON']].map(([k,label])=>'<a class="download" href="/files/'+esc(r.outputs[k])+'">'+label+'</a>').join(' ')+'</p><table><tr><th>Taxon</th><th>Stems</th><th>RA %</th><th>RIV %</th></tr>'+p.species_rows.slice(0,6).map(x=>'<tr><td>'+esc(x.species)+'</td><td>'+x.abundance+'</td><td>'+x.relative_abundance.toFixed(2)+'</td><td>'+x.riv.toFixed(2)+'</td></tr>').join('')+'</table><p class="hint">Recalculated from raw census abundance and basal area. Minor differences from published percentages reflect rounding. This run does not invoke Blender or register a new searchable archive record.</p>';
});
initProcess();
