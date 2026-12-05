"""Authenticated local client for the fixed-command Blender bridge."""
from pathlib import Path
import hashlib
import json
import urllib.request
import urllib.error


def runtime_path(root):
    root=Path(root).resolve()
    return root/'.runtime/live_blender'/(hashlib.sha256(str(root).encode()).hexdigest()[:16]+'.json')


def bridge_request(root,command,args=None,timeout=250):
    root=Path(root).resolve(strict=True);config=runtime_path(root)
    if not config.exists():
        raise RuntimeError('LIVE Blender is not connected. Open Blender and run scripts/live_blender_bridge.py start(PROJECT_ROOT), then reconnect. No background fallback was used.')
    settings=json.loads(config.read_text())
    if Path(settings['project_root']).resolve()!=root: raise RuntimeError('Bridge belongs to another project.')
    if command not in {'health','state','apply','transform','capture'}: raise ValueError('Unsupported live command.')
    data=None if command in {'health','state'} else json.dumps(args or {},allow_nan=False).encode()
    request=urllib.request.Request(settings['endpoint']+'/'+command,data=data,headers={'Authorization':'Bearer '+settings['token'],'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(request,timeout=timeout) as response: result=json.load(response)
    except urllib.error.HTTPError as exc:
        try: detail=json.loads(exc.read()).get('error',str(exc))
        except Exception: detail=str(exc)
        raise RuntimeError('LIVE Blender: '+detail) from exc
    except (urllib.error.URLError,TimeoutError,OSError) as exc:
        raise RuntimeError('LIVE Blender connection failed. Keep Blender open and finish any active modal operation. No background fallback was used. '+str(exc)) from exc
    if result.get('status')=='error': raise RuntimeError('LIVE Blender: '+result.get('error','Unknown error'))
    return result
