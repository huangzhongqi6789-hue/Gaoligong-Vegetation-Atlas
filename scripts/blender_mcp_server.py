"""Official-SDK MCP server for a real, already-running Blender session."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
os.environ.setdefault('MPLBACKEND','Agg')
from mcp.server.fastmcp import FastMCP
from geometry import make_geometry
from live_connection import bridge_request

mcp=FastMCP('Gaoligong Vegetation LIVE Blender',log_level='WARNING')
ROOT:Path


@mcp.tool()
def connect_live()->dict:
    """Verify the authenticated local bridge and read the real live scene state."""
    health=bridge_request(ROOT,'health',timeout=5);state=bridge_request(ROOT,'state',timeout=20)
    return {**state,'connection':health,'live':True}


@mcp.tool()
def read_live_scene()->dict:
    """Read project mesh counts, transforms and fingerprints from running Blender."""
    return bridge_request(ROOT,'state',timeout=30)


@mcp.tool()
def apply_live_run(run_id:str)->dict:
    """Import a generated run into a dedicated LIVE scene without changing other scenes."""
    return bridge_request(ROOT,'apply',{'run_id':run_id},timeout=60)


@mcp.tool()
def transform_live_object(object_name:str,location_delta:list[float]|None=None,scale_factor:float=1.,rotation_z:float=0.)->dict:
    """Transform one project-owned surface live. Rotation is a delta in degrees.

    location_delta is a three-value vector within ±20 per coordinate. scale_factor
    is 0.25–4 and rotation_z is ±180. Foreign scene objects cannot be transformed.
    """
    return bridge_request(ROOT,'transform',{'object_name':object_name,'location_delta':location_delta,'scale_factor':scale_factor,'rotation_z':rotation_z},timeout=30)


@mcp.tool()
def capture_live_scene(label:str='live_edit')->dict:
    """Capture current edited mesh/transform geometry as a new traceable version."""
    return bridge_request(ROOT,'capture',{'label':label})


@mcp.tool()
def build_landscape(image_ids:list[str],text_ids:list[str],relief:float=1.5,line_count:int=14,text_influence:float=.35,plot_ids:list[str]|None=None,metric:str='riv',layer:str='Woody')->dict:
    """Generate from selected records, apply to LIVE Blender, then capture its actual state.

    This tool requires an already-running connected Blender. It will fail clearly
    if disconnected; it never substitutes an isolated background render.
    """
    bridge_request(ROOT,'health',timeout=5)
    manifest=make_geometry(ROOT,image_ids,text_ids,relief,line_count,text_influence,plot_ids,metric,layer)
    applied=bridge_request(ROOT,'apply',{'run_id':manifest['run_id']},timeout=60)
    receipt=bridge_request(ROOT,'capture',{'label':'generated_live'})
    receipt.update({'tool':'build_landscape','live':True,'generated_run_id':manifest['run_id'],'generated_manifest':manifest['run_dir']+'/manifest.json','live_apply_fingerprint':applied['fingerprint']})
    return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--root',required=True,type=Path)
    args=parser.parse_args();ROOT=args.root.resolve(strict=True)
    mcp.run(transport='stdio')
