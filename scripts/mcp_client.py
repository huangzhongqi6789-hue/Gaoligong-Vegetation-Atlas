"""Notebook clients for actual MCP calls into a running Blender session."""
from __future__ import annotations
import argparse
import asyncio
from datetime import timedelta
import json
import os
from pathlib import Path
import sys
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client


async def _call_session(root,tool,arguments):
    root=Path(root).resolve(strict=True);server=Path(__file__).resolve().with_name('blender_mcp_server.py')
    env={k:v for k,v in os.environ.items() if k in {'MPLCONFIGDIR','TMPDIR'}}
    params=StdioServerParameters(command=sys.executable,args=[str(server),'--root',str(root)],cwd=str(root),env=env)
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write,read_timeout_seconds=timedelta(seconds=300)) as session:
            initialized=await session.initialize();available=await session.list_tools();names=[t.name for t in available.tools]
            if tool not in names: raise RuntimeError('LIVE MCP server did not expose '+tool)
            response=await session.call_tool(tool,arguments)
            if response.isError: raise RuntimeError('LIVE MCP call failed: '+' '.join(getattr(b,'text','') for b in response.content))
            value=response.structuredContent
            if value is None: value=json.loads('\n'.join(b.text for b in response.content if getattr(b,'type',None)=='text'))
            value=dict(value);value.update({'mcp_protocol_version':initialized.protocolVersion,'discovered_tools':names,'server_name':initialized.serverInfo.name,'tool':tool,'tool_arguments':arguments,'live':True})
            if value.get('outputs',{}).get('manifest'):
                run=(root/value['run_dir']).resolve(strict=True)
                if not run.is_relative_to(root): raise RuntimeError('Invalid live capture path.')
                (run/'receipt.json').write_text(json.dumps(value,indent=2));(root/'results/latest_mcp_receipt.json').write_text(json.dumps(value,indent=2))
            return value


async def _call(root,tool,arguments):
    try:
        return await _call_session(root,tool,arguments)
    except BaseExceptionGroup as group:
        messages=[]
        def collect(exc):
            if isinstance(exc,BaseExceptionGroup):
                for child in exc.exceptions: collect(child)
            else: messages.append(str(exc))
        collect(group)
        raise RuntimeError(' | '.join(dict.fromkeys(messages))) from None


async def live_connect(root): return await _call(root,'connect_live',{})
async def live_read_scene(root): return await _call(root,'read_live_scene',{})
async def live_apply_run(root,run_id): return await _call(root,'apply_live_run',{'run_id':str(run_id)})
async def live_transform_object(root,object_name,location_delta=None,scale_factor=1.,rotation_z=0.):
    return await _call(root,'transform_live_object',{'object_name':str(object_name),'location_delta':location_delta,'scale_factor':float(scale_factor),'rotation_z':float(rotation_z)})
async def live_capture_scene(root,label='live_edit'): return await _call(root,'capture_live_scene',{'label':str(label)})
async def generate_scene(root,image_ids,text_ids=None,relief=1.5,line_count=14,text_influence=.35,plot_ids=None,metric='riv',layer='Woody'):
    return await _call(root,'build_landscape',{'image_ids':list(image_ids),'text_ids':[] if text_ids is None else list(text_ids),'relief':float(relief),'line_count':int(line_count),'text_influence':float(text_influence),'plot_ids':plot_ids,'metric':metric,'layer':layer})


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('root',type=Path,nargs='?',default=Path(__file__).resolve().parents[1]);parser.add_argument('--read',action='store_true');parser.add_argument('--images',nargs='*');parser.add_argument('--texts',nargs='*',default=[])
    args=parser.parse_args()
    call=live_read_scene(args.root) if args.read else generate_scene(args.root,args.images,args.texts) if args.images else live_connect(args.root)
    print(json.dumps(asyncio.run(call),indent=2))
