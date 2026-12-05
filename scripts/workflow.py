"""Executable catalogue -> translation -> live scene -> catalogue iteration loop."""
from pathlib import Path
from datetime import datetime, timezone
import asyncio
import json
import uuid


def record_event(root, action, *, inputs=None, result=None):
    root=Path(root)
    path=root/'results/workflow_events.json'
    events=json.loads(path.read_text()) if path.exists() else []
    event={'event_id':uuid.uuid4().hex[:12], 'time_utc':datetime.now(timezone.utc).isoformat(),
           'action':action, 'inputs':inputs or {}, 'result':result or {}}
    events.append(event)
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(events,indent=2))
    temporary.replace(path)
    return event


async def translate_and_register(root, searcher, image_ids, text_ids=None,
                                 relief=1.5, line_count=14, text_influence=.35,plot_ids=None,metric='riv',layer='Woody'):
    from mcp_client import generate_scene
    from catalogue import register_run
    args={'image_ids':list(image_ids), 'text_ids':list(text_ids or []),
          'relief':float(relief), 'line_count':int(line_count), 'text_influence':float(text_influence),'plot_ids':plot_ids,'metric':metric,'layer':layer}
    receipt=await generate_scene(root, **args)
    registration=await asyncio.to_thread(register_run, root, receipt)
    searcher.refresh()
    event=record_event(root,'translate_and_register',inputs=args,
                       result={'run_id':receipt['run_id'],'registration':registration})
    return {'receipt':receipt,'registration':registration,'event':event}


async def capture_and_register(root, searcher, label='manual_edit'):
    from mcp_client import live_capture_scene
    from catalogue import register_run
    receipt=await live_capture_scene(root,label=label)
    registration=await asyncio.to_thread(register_run,root,receipt)
    searcher.refresh()
    event=record_event(root,'capture_and_register',inputs={'label':label},
                       result={'run_id':receipt['run_id'],'registration':registration})
    return {'receipt':receipt,'registration':registration,'event':event}


def load_run(root, run_id):
    root=Path(root).resolve()
    path=(root/'derived/runs'/run_id/'manifest.json').resolve()
    if not path.is_relative_to(root/'derived/runs'):raise ValueError('Invalid run ID.')
    if not path.is_file():path=root/'derived/live_versions'/run_id/'manifest.json'
    return json.loads(path.read_text())


def run_choices(root):
    root=Path(root)
    choices=[]
    paths=list((root/'derived/runs').glob('*/manifest.json'))+list((root/'derived/live_versions').glob('*/manifest.json'))
    for path in sorted(paths,key=lambda p:p.stat().st_mtime):
        manifest=json.loads(path.read_text())
        choices.append((manifest['run_id'],manifest))
    return choices
