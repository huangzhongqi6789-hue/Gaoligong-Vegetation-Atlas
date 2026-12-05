"""Find an installed environment without silently installing packages."""
from pathlib import Path
import os
import subprocess
import sys
from runtime_config import ROOT, configure, local_settings


def main():
    configure()
    candidates = [local_settings().get('python'), ROOT / '.venv/bin/python',
                  ROOT.parents[1] / 'work/venv/bin/python', sys.executable]
    probe = 'import numpy,pandas,sklearn,PIL,matplotlib,torch,transformers,mcp,filelock,requests,jsonschema'
    for candidate in candidates:
        if not candidate or not Path(candidate).is_file():
            continue
        check = subprocess.run([str(candidate), '-c', probe], capture_output=True)
        if check.returncode == 0:
            script = 'launch_notebooks.py' if '--notebooks' in sys.argv else 'launch_website.py'
            os.execv(str(candidate), [str(candidate), str(ROOT / 'scripts' / script)])
    raise SystemExit('Python environment missing. See README.md: create .venv and install requirements.txt, then reopen this launcher.')


if __name__ == '__main__':
    main()
