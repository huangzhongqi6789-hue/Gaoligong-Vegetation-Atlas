"""Project-local configuration; machine paths and bridge tokens stay out of exports."""
from pathlib import Path
import json
import os

ROOT = Path(__file__).resolve().parents[1]


def local_settings():
    path = ROOT / '.local-runtime.json'
    return json.loads(path.read_text()) if path.is_file() else {}


def configure():
    runtime = ROOT / '.runtime'
    runtime.mkdir(exist_ok=True)
    os.environ.setdefault('MPLCONFIGDIR', str(runtime / 'mpl'))
    os.environ.setdefault('MPLBACKEND', 'Agg')
    os.environ.setdefault('TOKENIZERS_PARALLELISM', 'false')
    os.environ.setdefault('LOKY_MAX_CPU_COUNT', '4')
    candidates = [ROOT / 'models/clip', ROOT.parents[1] / 'work/model']
    configured = local_settings().get('clip_model_dir')
    if configured:
        candidates.insert(0, Path(configured).expanduser())
    for path in candidates:
        if (path / 'model.safetensors').is_file():
            os.environ.setdefault('CLIP_MODEL_DIR', str(path))
            break
    return runtime
