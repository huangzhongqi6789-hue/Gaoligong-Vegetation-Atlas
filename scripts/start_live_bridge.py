from pathlib import Path
import sys,importlib.util
ROOT=Path(__file__).resolve().parents[1]
name='gaoligong_live_bridge'
if name in sys.modules: module=sys.modules[name]
else:
 spec=importlib.util.spec_from_file_location(name,ROOT/'scripts/live_blender_bridge.py');module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
print(module.start(ROOT,port=0))
