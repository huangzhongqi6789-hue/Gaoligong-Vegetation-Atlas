"""Start the project and verify identity before reusing a running server."""
from pathlib import Path
import json, subprocess, sys, time, urllib.request, webbrowser
from runtime_config import ROOT, configure
from live_connection import bridge_request

def ready(url):
    try:
        with urllib.request.urlopen(url+'/api/bootstrap',timeout=2) as response:
            result=json.load(response)
    except (OSError,ValueError):
        return False
    if result.get('project_root')!=str(ROOT):
        raise RuntimeError('Port 8896 belongs to a different project. Close its server before reopening this one.')
    return True

def main():
    runtime=configure();url='http://127.0.0.1:8896'
    if not ready(url):
        with (runtime/'website.log').open('a') as log:
            server=subprocess.Popen([sys.executable,str(ROOT/'scripts/web_server.py')],cwd=ROOT,stdout=log,stderr=log)
        for _ in range(90):
            if server.poll() is not None:
                raise SystemExit('Website could not start. Read .runtime/website.log for the error.')
            if ready(url):break
            time.sleep(.5)
        else:raise SystemExit('Website startup timed out. Read .runtime/website.log.')
    try:bridge_request(ROOT,'health',timeout=2)
    except Exception:
        blender=Path('/Applications/Blender.app/Contents/MacOS/Blender')
        if blender.is_file():
            with (runtime/'blender.log').open('a') as log:
                subprocess.Popen([str(blender),'--python',str(ROOT/'scripts/start_live_bridge.py')],stdout=log,stderr=log)
    webbrowser.open(url)
    print('Opened '+url+'\nUse Run a process for fresh census-to-drawing-to-sound output.\nLive Blender status is checked separately in the page.')

if __name__=='__main__':main()
