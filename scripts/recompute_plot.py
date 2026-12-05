"""Recompute a measured plot from raw census rows and produce fresh outputs.

No CLIP, Ollama or Blender connection is needed. These outputs are documented
derivatives, not new source observations or newly registered archive records.
"""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import math
import uuid

LAYERS = ('Woody', 'Tree', 'Shrub and sapling')


def compute_plot(root, plot_id, layer='Woody'):
    root = Path(root)
    if layer not in LAYERS:
        raise ValueError('Unknown DBH stratum.')
    plots = json.loads((root/'data/plot_metadata.json').read_text())
    meta = next((p for p in plots if p['Plot_ID'] == plot_id), None)
    if meta is None:
        raise ValueError('Choose a published GMT01 plot.')
    raw = json.loads((root/'data/plant_community.json').read_text())
    rows = [r for r in raw if r['Plot_ID'] == plot_id and r['Layer'] == layer]
    total = sum(int(r['abundance']) for r in rows)
    basal = sum(float(r['BA (m2/ha)']) for r in rows)
    species = []
    for r in rows:
        ra = 100*int(r['abundance'])/total if total else 0
        rba = 100*float(r['BA (m2/ha)'])/basal if basal else 0
        species.append({'species': r['spLatin'], 'source_name_cn': r['spCN'],
                        'abundance': int(r['abundance']), 'basal_area_m2_ha': float(r['BA (m2/ha)']),
                        'relative_abundance': ra, 'relative_dominance': rba, 'riv': (ra+rba)/2,
                        'published_riv': float(r['RIV (%)'])})
    # Original source order breaks ties, matching the earlier analysis.
    species.sort(key=lambda r: -r['riv'])
    counts = {}
    for r in species:
        counts[r['species']] = counts.get(r['species'], 0) + r['abundance']
    probabilities = [n/total for n in counts.values() if n and total]
    return {'plot_id': plot_id, 'layer': layer, 'elevation_m': float(meta['Elevation (m)']),
            'year': int(meta['YearCensusFirst']), 'area_m2': float(meta['Area (m2)']),
            'taxon_richness': len(probabilities), 'stem_count': total,
            'stem_density_ha': total*10000/float(meta['Area (m2)']),
            'basal_area_m2_ha': basal, 'shannon': -sum(p*math.log(p) for p in probabilities),
            'species_rows': species}


def run(root, plot_id, layer='Woody'):
    root = Path(root).resolve()
    from botanical_walk import card, synthesize, RULES
    plot = compute_plot(root, plot_id, layer)
    identifier = uuid.uuid4().hex[:16]
    out = root/'derived/recomputed'/identifier
    out.mkdir(parents=True)
    card(plot, out)
    score, duration = synthesize(plot['species_rows'][:6], out/'data_melody.wav')
    paths = {'drawing_png': out/'botanical_card.png', 'drawing_svg': out/'botanical_card.svg',
             'audio': out/'data_melody.wav'}
    result = {'run_id': identifier, 'created_at_utc': datetime.now(timezone.utc).isoformat(),
              'kind': 'fresh source recomputation; not an archive registration or a live Blender operation',
              'plot': plot, 'score': score, 'audio_duration_s': duration, 'rules': RULES,
              'source_sha256': {name: hashlib.sha256((root/name).read_bytes()).hexdigest()
                                for name in ['data/plant_community.json', 'data/plot_metadata.json']},
              'algorithm_sha256': {Path(p).name: hashlib.sha256(Path(p).read_bytes()).hexdigest()
                                   for p in [__file__, str(Path(__file__).with_name('botanical_walk.py'))]},
              'parent_ids': ['plot_'+plot_id], 'layer': layer,
              'outputs': {k: str(p.relative_to(root)) for k, p in paths.items()},
              'output_sha256': {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in paths.items()}}
    result['outputs']['manifest'] = str((out/'manifest.json').relative_to(root))
    (out/'manifest.json').write_text(json.dumps(result, indent=2))
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('plot_id')
    parser.add_argument('--layer', choices=LAYERS, default='Woody')
    args = parser.parse_args()
    from runtime_config import ROOT, configure
    configure()
    print(json.dumps(run(ROOT, args.plot_id, args.layer), indent=2))
