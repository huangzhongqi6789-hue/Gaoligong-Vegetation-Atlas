"""Persistent generated-asset catalogue and source/derived retrieval.

A generated drawing/model is a derived record, never an additional independent
source item. Drawing PNGs are re-encoded with CLIP. A model is measured from its
actual OBJ and uses its rendered PNG as a VIEW PROXY for visual retrieval; this
is explicitly not a 3D encoder. Registered drawings/renders can be selected as
image inputs for the next geometry run without changing the original datasets.

Public API:
    register_run(root, receipt_or_manifest) -> registration summary
    engine = CatalogueSearchEngine(root, source_rows, source_features)
    engine.refresh()
    engine.search('river', mode='Semantic', origin='derived')

Search returns separate image/text/drawing/model lists, independently ranked.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from filelock import FileLock
import numpy as np
from PIL import Image
from sklearn.feature_extraction.text import TfidfVectorizer

SCHEMA_VERSION = 'generated-catalogue-v1'
GROUPS = ('image', 'text', 'drawing', 'model')


def _now():
    return datetime.now(timezone.utc).isoformat()


def _sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def _path(root, value, *, exists=True):
    path = (root / str(value)).resolve(strict=exists)
    if not path.is_relative_to(root):
        raise ValueError('Catalogue asset path escapes the project: ' + str(value))
    return path


def _relative(root, value):
    return str(_path(root, value).relative_to(root))


def _load_json(path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else default


def _atomic_json(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def _atomic_features(path, ids, matrix):
    temporary = path.with_suffix('.tmp.npz')
    np.savez_compressed(temporary, ids=np.asarray(ids, dtype=str), embeddings=np.asarray(matrix, dtype=np.float32))
    temporary.replace(path)


def derived_id(run_id, asset_type):
    """Stable IDs for a particular run and its drawing/model/render assets."""
    if asset_type not in ('drawing', 'model', 'image'):
        raise ValueError('asset_type must be drawing, model or image.')
    token = re.sub(r'[^A-Za-z0-9_-]+', '_', str(run_id)).strip('_')
    if not token or len(token) > 64:
        token = _signature(str(run_id))[:24]
    return f'derived_{token}_{asset_type}'


def measure_obj(path):
    """Read real OBJ vertices/faces; report open-surface area, not solid volume."""
    vertices = []
    faces = []
    names = []
    for line in Path(path).read_text(encoding='utf-8', errors='strict').splitlines():
        tokens = line.split()
        if not tokens:
            continue
        if tokens[0] == 'v' and len(tokens) >= 4:
            vertices.append([float(v) for v in tokens[1:4]])
        elif tokens[0] == 'o':
            names.append(' '.join(tokens[1:]))
        elif tokens[0] == 'f':
            indices = [int(t.split('/')[0]) for t in tokens[1:]]
            faces.append([i - 1 if i > 0 else len(vertices) + i for i in indices])
    points = np.asarray(vertices, dtype=float)
    if not len(points) or not np.isfinite(points).all():
        raise ValueError('OBJ has no finite vertices.')
    area = 0.0
    edges = Counter()
    for face in faces:
        if len(face) < 3 or any(i < 0 or i >= len(points) for i in face):
            raise ValueError('OBJ has an invalid face.')
        for j in range(1, len(face) - 1):
            area += float(np.linalg.norm(np.cross(points[face[j]] - points[face[0]], points[face[j+1]] - points[face[0]])) / 2)
        for a, b in zip(face, face[1:] + face[:1]):
            edges[tuple(sorted((a, b)))] += 1
    minimum, maximum = points.min(0), points.max(0)
    return {'vertex_count': len(vertices), 'face_count': len(faces),
            'object_count': len(names), 'object_names': names,
            'bounds_min': minimum.tolist(), 'bounds_max': maximum.tolist(),
            'bounds_extent': (maximum-minimum).tolist(), 'surface_area': area,
            'boundary_edges': sum(n == 1 for n in edges.values()),
            'measurement_note': 'Measured OBJ coordinates in authored scene units; surface area does not imply a watertight solid or geographic elevation.'}


def measure_svg(path):
    document = ET.parse(path).getroot()
    counts = Counter(element.tag.rsplit('}', 1)[-1] for element in document.iter())
    return {'svg_elements': dict(counts), 'view_box': document.attrib.get('viewBox'),
            'measurement_note': 'Element counts from the actual generated SVG.'}


def _raster_measurements(path):
    with Image.open(path) as image:
        pixels = np.asarray(image.convert('RGB'), dtype=float) / 255
    gray = pixels.mean(2)
    return {'width': int(pixels.shape[1]), 'height': int(pixels.shape[0]),
            'mean_rgb': pixels.mean((0, 1)).tolist(),
            'edge_energy': float((np.abs(np.diff(gray, axis=0)).mean() + np.abs(np.diff(gray, axis=1)).mean()) / 2)}


def _analysis_context(root, encoder, model_info):
    if encoder is not None:
        if not model_info or not model_info.get('model_id'):
            raise ValueError('A custom encoder requires explicit model_info; test vectors must not be labelled as CLIP inference.')
        info = dict(model_info)
        classes = list(info.pop('classes'))
        prototypes = np.asarray(info.pop('image_prototypes'), dtype=np.float32)
        return encoder, info, classes, prototypes
    import analysis
    metadata = _load_json(root/'results/model_metadata.json')
    if metadata is None:
        raise FileNotFoundError('Analyse the source catalogues before registering generated assets.')
    expected = analysis.feature_config()
    if any(metadata.get(k) != v for k, v in expected.items()):
        raise ValueError('Source model configuration changed; update source features first.')
    with np.load(root/'results/features.npz') as archive:
        prototypes = np.array(archive['image_prototypes'], dtype=np.float32)
    info = {**expected, 'weights_sha256': metadata.get('weights_sha256'),
            'image_prototypes_sha256': hashlib.sha256(prototypes.tobytes()).hexdigest(),
            'source_model_versions': metadata.get('versions', {})}
    return analysis.encode_images, info, list(metadata['classes']), prototypes


def _manifest(root, value):
    if isinstance(value, (str, Path)):
        value = _load_json(_path(root, value))
    if not isinstance(value, dict):
        raise TypeError('Pass a real run receipt, manifest, or path to one.')
    receipt = dict(value)
    manifest_path = receipt.get('outputs', {}).get('manifest')
    manifest = _load_json(_path(root, manifest_path)) if manifest_path else dict(receipt)
    outputs = {**manifest.get('outputs', {}), **receipt.get('outputs', {})}
    run_id = receipt.get('run_id') or receipt.get('version_id') or manifest.get('run_id') or manifest.get('version_id')
    if not run_id:
        raise ValueError('The run must have a stable run_id or version_id.')
    run_dir = receipt.get('run_dir') or manifest.get('run_dir')
    if run_dir:
        # Capture receipts may point to an existing render without repeating it
        # in the manifest. Discovery is limited to the declared run directory.
        for key, filename in [('render', 'render.png'), ('blend', 'landscape.blend'),
                              ('drawing_only_png', 'drawing_only.png')]:
            candidate = _path(root, str(Path(run_dir)/filename), exists=False)
            if key not in outputs and candidate.is_file():
                outputs[key] = str(candidate.relative_to(root))
    return receipt, manifest, outputs, str(run_id)


def _ancestry(parents, lookup):
    ancestors = []
    original = []
    for parent in parents:
        if parent not in lookup:
            raise ValueError('Unknown parent ID; register its producing run first: ' + parent)
        record = lookup[parent]
        ancestors.extend([parent] + record.get('ancestor_ids', []))
        if record.get('origin', 'source') != 'derived':
            original.append(parent)
        original.extend(record.get('source_ancestor_ids', []))
    return list(dict.fromkeys(ancestors)), list(dict.fromkeys(original))


def register_run(root, receipt_or_manifest, *, encoder=None, model_info=None):
    """Register, reanalyse and index actual outputs, with idempotent stable IDs.

    By default this runs genuine CLIP image inference on new/changed visual
    files. Models use their own render as a view proxy, explicitly labelled.
    An injectable encoder is for isolated tests or an explicitly named model;
    it must carry model_info and is never silently called CLIP.

    Only the supplied run is registered. Existing folders are not auto-scanned.
    If a pre-render manifest is supplied, available drawings can be registered
    and missing render/model assets are reported as pending, never fabricated.
    """
    root = Path(root).resolve(strict=True)
    results = root/'results'
    results.mkdir(exist_ok=True)
    with FileLock(str(results/'.derived_catalogue.lock')):
        catalogue_path = results/'derived_catalogue.json'
        old_records = _load_json(catalogue_path, [])
        if not isinstance(old_records, list):
            raise ValueError('derived_catalogue.json must be a list.')
        source_records = _load_json(results/'catalogue.json', [])
        lookup = {r['id']: r for r in source_records + old_records}
        receipt, manifest, outputs, run_id = _manifest(root, receipt_or_manifest)
        declared_hashes = {**manifest.get('output_sha256', {}), **receipt.get('output_sha256', {})}
        for key, expected_hash in declared_hashes.items():
            if key in outputs and _sha(_path(root, outputs[key])) != expected_hash:
                raise ValueError('Generated asset differs from its producing receipt; capture a new version: ' + key)
        selection = receipt.get('selection') or manifest.get('selection') or {}
        explicit_parents = receipt.get('parent_ids') or manifest.get('parent_ids')
        parents = list(dict.fromkeys(explicit_parents or (selection.get('image_ids', []) + selection.get('text_ids', []))))
        if not parents:
            raise ValueError('Generated assets need actual selected parent IDs.')
        ancestor_ids, source_ancestor_ids = _ancestry(parents, lookup)
        iteration = 1 + max(int(lookup[p].get('iteration', 0)) for p in parents)
        parameters = receipt.get('parameters') or manifest.get('parameters') or {}
        query_tags = list(dict.fromkeys(t for p in parents for t in lookup[p].get('query_tags', [])))
        model_id = derived_id(run_id, 'model')
        specifications = []
        drawing = outputs.get('drawing_only_png') or outputs.get('drawing_png')
        if drawing:
            asset_paths = {'png': _relative(root, drawing)}
            svg = outputs.get('drawing_only_svg') or outputs.get('drawing_svg')
            if svg: asset_paths['svg'] = _relative(root, svg)
            if outputs.get('audio'): asset_paths['audio'] = _relative(root, outputs['audio'])
            specifications.append(('drawing', asset_paths['png'], asset_paths,
                                   manifest.get('drawing_representation') or ('pure generated contour drawing' if outputs.get('drawing_only_png') else 'combined source-and-drawing figure')))
        if outputs.get('render'):
            render = _relative(root, outputs['render'])
            if outputs.get('obj'):
                assets = {'obj': _relative(root, outputs['obj']), 'render': render}
                if outputs.get('blend'): assets['blend'] = _relative(root, outputs['blend'])
                specifications.append(('model', render, assets, 'rendered-view proxy of the actual OBJ; not a 3D encoder'))
            specifications.append(('image', render, {'render': render}, 'rendered image of the generated model'))
        if not specifications:
            raise ValueError('No actual generated raster, drawing or rendered model is available.')
        image_encoder, info, classes, prototypes = _analysis_context(root, encoder, model_info)
        config_signature = _signature({'model_info': info, 'classes': classes, 'image_prototypes_sha256': hashlib.sha256(prototypes.tobytes()).hexdigest()})
        old_meta = _load_json(results/'derived_model_metadata.json', {})
        vectors = {}
        feature_path = results/'derived_features.npz'
        if feature_path.is_file():
            with np.load(feature_path) as archive:
                vectors = {str(i): np.asarray(v) for i, v in zip(archive['ids'], archive['embeddings'])}
        records = {r['id']: r for r in old_records}
        new_ids = []
        for role, visual_path, assets, representation in specifications:
            record_id = derived_id(run_id, role)
            role_parents = [model_id] if role == 'image' and any(s[0] == 'model' for s in specifications) else parents
            if role == 'image' and model_id in records:
                role_ancestors, role_sources = _ancestry(role_parents, {**lookup, **records})
            else:
                role_ancestors, role_sources = ancestor_ids, source_ancestor_ids
            hashes = {name: _sha(_path(root, path)) for name, path in assets.items()}
            base = {'id': record_id, 'filename': Path(visual_path).name,
                    'path': visual_path, 'modality': 'image', 'origin': 'derived',
                    'asset_type': role, 'display_group': role, 'run_id': run_id,
                    'run_dir': receipt.get('run_dir') or manifest.get('run_dir'),
                    'title': manifest.get('title') or f'Generated {role} · {run_id}',
                    'description': manifest.get('description') or f'Generated {role} from {len(selection.get("image_ids", []))} image inputs and {len(selection.get("text_ids", []))} text inputs. Recorded parameters: {json.dumps(parameters, sort_keys=True)}. Visual representation: {representation}.',
                    'tags': list(dict.fromkeys(['generated', role] + query_tags)),
                    'query_tags': query_tags, 'source_url': '',
                    'parent_ids': role_parents, 'ancestor_ids': role_ancestors,
                    'source_ancestor_ids': role_sources, 'iteration': iteration,
                    'parameters': parameters, 'asset_paths': assets,
                    'asset_sha256': hashes, 'visual_representation': representation,
                    'visual_sha256': _sha(_path(root, visual_path)),
                    'provenance_note': 'Derived output, not an independent source dataset item.',
                    'raster_measurements': _raster_measurements(_path(root, visual_path))}
            if role == 'model':
                base['mesh_path'] = assets['obj']
                base['blend_path'] = assets.get('blend')
                base['geometry_measurements'] = measure_obj(_path(root, assets['obj']))
            if role == 'drawing' and 'svg' in assets:
                base['svg_path'] = assets['svg']
                base['drawing_measurements'] = measure_svg(_path(root, assets['svg']))
            base['registration_signature'] = _signature(base)
            old = records.get(record_id)
            if old and old.get('registration_signature') == base['registration_signature']:
                base = old
            else:
                base['created_at_utc'] = old.get('created_at_utc') if old else _now()
                base['registered_at_utc'] = _now()
            records[record_id] = base
            new_ids.append(record_id)
        pending = []
        for record_id, record in records.items():
            analysis = record.get('analysis', {})
            if (record_id not in vectors or old_meta.get('config_signature') != config_signature
                    or analysis.get('input_sha256') != record['visual_sha256']
                    or analysis.get('config_signature') != config_signature):
                pending.append(record_id)
        # Several logical assets can share a render. Encode each distinct visual
        # byte hash once, retaining separate typed records and source lineage.
        by_visual = {}
        for record_id in pending:
            record = records[record_id]
            by_visual.setdefault(record['visual_sha256'], []).append(record_id)
        if by_visual:
            representatives = [values[0] for values in by_visual.values()]
            paths = [_path(root, records[r]['path']) for r in representatives]
            matrix = np.asarray(image_encoder(paths), dtype=np.float32)
            if matrix.ndim != 2 or matrix.shape != (len(paths), prototypes.shape[1]) or not np.isfinite(matrix).all():
                raise ValueError('Encoder returned incompatible or non-finite features.')
            lengths = np.linalg.norm(matrix, axis=1, keepdims=True)
            if (lengths <= 0).any(): raise ValueError('Encoder returned a zero feature vector.')
            matrix = matrix / lengths
            for vector, (_, ids) in zip(matrix, by_visual.items()):
                logits = 30 * (vector @ prototypes.T)
                probabilities = np.exp(logits-logits.max()); probabilities /= probabilities.sum()
                for record_id in ids:
                    vectors[record_id] = vector
                    record = records[record_id]
                    record['predicted_label'] = classes[int(probabilities.argmax())]
                    record['semantic_weights'] = probabilities.tolist()
                    record['relative_weight'] = float(probabilities.max())
                    record['model_entropy'] = float(-(probabilities*np.log(probabilities+1e-12)).sum()/np.log(len(classes)))
                    record['mean_rgb'] = record['raster_measurements']['mean_rgb']
                    record['edge_energy'] = record['raster_measurements']['edge_energy']
                    record['analysis'] = {'model_id': info['model_id'], 'config_signature': config_signature,
                                          'input_sha256': record['visual_sha256'],
                                          'representation': record['visual_representation'],
                                          'analysed_at_utc': _now(),
                                          'score_note': 'Relative softmax weights over declared labels, not calibrated accuracy.'}
        final_records = [records[key] for key in sorted(records)]
        changed = final_records != old_records
        if changed or pending or not feature_path.is_file():
            ids = [r['id'] for r in final_records]
            _atomic_features(feature_path, ids, np.vstack([vectors[i] for i in ids]))
            _atomic_json(results/'derived_model_metadata.json', {'schema_version': SCHEMA_VERSION,
                         'config_signature': config_signature, 'model_info': info,
                         'classes': classes, 'feature_count': len(ids),
                         'features_sha256': _sha(feature_path),
                         'representation_note': 'All embeddings are visual CLIP-style image features. Model records use rendered-view proxies; OBJ measurements are stored separately.'})
            _atomic_json(catalogue_path, final_records)
        return {'run_id': run_id, 'registered_ids': new_ids,
                'records': [records[i] for i in new_ids], 'new_or_updated': changed,
                'reanalysed_ids': pending, 'catalogue_size': len(final_records),
                'iteration': iteration,
                'pending_assets': [] if outputs.get('render') and outputs.get('obj') else ['rendered model'],
                'catalogue_path': 'results/derived_catalogue.json'}


class CatalogueSearchEngine:
    """Source and generated assets, ranked independently by display modality."""
    def __init__(self, root, source_rows, source_features, *, query_encoder=None):
        self.root = Path(root).resolve(strict=True)
        self.source_rows = [r for r in source_rows if r.get('origin', 'source') != 'derived']
        self.source_features = source_features
        self.query_encoder = query_encoder
        self.query_cache = dict(zip(source_features['query_words'].tolist(), source_features['query_embeddings']))
        self.refresh()

    def refresh(self):
        results = self.root/'results'
        with FileLock(str(results/'.derived_catalogue.lock')):
            derived = _load_json(results/'derived_catalogue.json', [])
            meta = _load_json(results/'derived_model_metadata.json', {})
            path = results/'derived_features.npz'
            vectors = {}
            if path.is_file():
                if meta.get('features_sha256') != _sha(path):
                    raise ValueError('Generated feature cache was changed; reanalyse registered assets.')
                with np.load(path) as archive:
                    vectors = dict(zip(archive['ids'].tolist(), archive['embeddings']))
            for record in derived:
                if _sha(_path(self.root, record['path'])) != record['visual_sha256']:
                    raise ValueError('Registered generated image changed; register its run again: ' + record['id'])
                if record['id'] not in vectors:
                    raise ValueError('Generated asset has no analysed feature: ' + record['id'])
        source_meta = _load_json(results/'model_metadata.json', {})
        stored_info = meta.get('model_info', {})
        if derived and source_meta:
            for key in ('model_id', 'weights_sha256', 'classes', 'descriptions', 'encoding_version', 'image_prompt_ensemble'):
                if key in source_meta and stored_info.get(key) != source_meta[key]:
                    raise ValueError('Source/derived model configurations differ; register generated runs again.')
        self.classes = list(meta.get('classes') or source_meta.get('classes') or [])
        if not self.classes:
            import analysis
            self.classes = list(analysis.CLASSES)
        self.rows = list(self.source_rows) + derived
        self.groups = {group: [] for group in GROUPS}
        self.embeddings = {group: [] for group in GROUPS}
        counters = {'image': 0, 'text': 0}
        for record in self.source_rows:
            modality = record['modality']
            if modality not in counters: continue
            self.groups[modality].append({**record, 'origin': 'source', 'display_group': modality})
            self.embeddings[modality].append(self.source_features[modality+'_embeddings'][counters[modality]])
            counters[modality] += 1
        for record in derived:
            group = record['display_group']
            self.groups[group].append(record)
            self.embeddings[group].append(vectors[record['id']])
        self.vectorizers = {}; self.matrices = {}
        for group, records in self.groups.items():
            if not records: continue
            documents = [' '.join([str(r.get('title', '')), str(r.get('description', '')),
                                   str(r.get('text', '')), ' '.join(r.get('query_tags', [])),
                                   ' '.join(r.get('tags', []))]) for r in records]
            vectorizer = TfidfVectorizer(stop_words='english', ngram_range=(1, 2))
            self.matrices[group] = vectorizer.fit_transform(documents)
            self.vectorizers[group] = vectorizer
            self.embeddings[group] = np.asarray(self.embeddings[group], dtype=np.float32)
        return self

    def search(self, query, mode='Keyword', top_k=6, topic='All', origin='All', groups=None):
        result = {group: [] for group in GROUPS}
        query = query.strip()
        if not query or top_k <= 0: return result
        allowed = set(GROUPS if groups is None or groups == 'All' else ([groups] if isinstance(groups, str) else groups))
        origin = {'original': 'source', 'generated': 'derived'}.get(str(origin).lower(), str(origin).lower())
        if origin not in {'all', 'source', 'derived'}: raise ValueError('origin must be All, source or derived.')
        if mode == 'Semantic':
            if query.lower() not in self.query_cache:
                if self.query_encoder is None:
                    import analysis
                    encoded = analysis.encode_texts([query])[0]
                else:
                    encoded = self.query_encoder([query])
                    if isinstance(encoded, tuple): encoded = encoded[0]
                vector = np.asarray(encoded, dtype=np.float32)[0]
                self.query_cache[query.lower()] = vector/np.linalg.norm(vector)
            vector = self.query_cache[query.lower()]
        classes = self.classes
        for group, records in self.groups.items():
            if group not in allowed or not records: continue
            if mode == 'Semantic':
                scores = self.embeddings[group] @ vector
            elif mode == 'Model tag':
                terms = query.lower().split()
                indices = [i for i, label in enumerate(classes) if label in terms or query.lower() == label]
                scores = np.array([sum(r['semantic_weights'][i] for i in indices) for r in records])
            elif mode == 'Keyword':
                scores = (self.matrices[group] @ self.vectorizers[group].transform([query]).T).toarray().ravel()
            else: raise ValueError('Unknown retrieval mode.')
            for index in np.argsort(-scores, kind='stable'):
                record = records[int(index)]
                if origin != 'all' and record.get('origin', 'source') != origin: continue
                if topic != 'All' and record.get('predicted_label') != topic: continue
                if mode != 'Semantic' and scores[index] <= 0: continue
                result[group].append({**record, 'retrieval_score': float(scores[index]),
                                      'retrieval_rank': len(result[group])+1,
                                      'retrieval_mode': mode})
                if len(result[group]) >= top_k: break
        return result
