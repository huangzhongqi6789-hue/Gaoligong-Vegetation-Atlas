"""Open the notebooks in the environment used by the project."""
import os
import sys
from runtime_config import ROOT, configure

runtime = configure()
os.environ['JUPYTER_RUNTIME_DIR'] = str(runtime / 'jupyter')
os.environ['IPYTHONDIR'] = str(runtime / 'ipython')
os.execv(sys.executable, [sys.executable, '-m', 'jupyterlab', '--notebook-dir=' + str(ROOT)])
