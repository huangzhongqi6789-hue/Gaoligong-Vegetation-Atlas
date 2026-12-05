"""Prepare separate code and data archives; never publish them automatically."""
from pathlib import Path
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    destination = ROOT.parent
    excluded = {'.runtime', '.local-runtime.json', '.venv', 'models', '__pycache__', '.ipynb_checkpoints', '.DS_Store'}
    code, data = [], []
    for path in sorted(ROOT.rglob('*')):
        if not path.is_file():
            continue
        relative = path.relative_to(ROOT)
        if any(part in excluded for part in relative.parts) or path.suffix in {'.pyc', '.lock'}:
            continue
        if relative.parts[0] in {'scripts', 'web'} or (len(relative.parts) == 1 and path.suffix in {'.ipynb', '.command'}):
            code.append(path)
        elif relative.parts[0] in {'data', 'derived', 'results', 'licenses'} or (len(relative.parts) == 1 and path.suffix in {'.blend', '.obj', '.svg', '.png'}):
            data.append(path)
        elif relative.name in {'README.md', 'requirements.txt', '.gitignore'}:
            code.append(path)
    report = []
    for name, files in [('Gaoligong_Code_12-07.zip', code), ('Gaoligong_Data_12-07.zip', data)]:
        archive = destination/name
        with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=5) as output:
            for path in files:
                info = zipfile.ZipInfo.from_file(path, str(Path(ROOT.name)/path.relative_to(ROOT)))
                # ZipInfo.from_file preserves executable permissions of the launchers.
                output.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=5)
        with zipfile.ZipFile(archive) as output:
            assert output.testzip() is None
            assert not any('.runtime' in Path(p).parts or '.local-runtime.json' in Path(p).parts for p in output.namelist())
        report.append({'file': name, 'files': len(files), 'size_bytes': archive.stat().st_size,
                       'sha256': hashlib.sha256(archive.read_bytes()).hexdigest()})
    (destination/'package_receipt.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
