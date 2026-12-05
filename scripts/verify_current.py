"""Verify current calculations and HTTP handlers without opening a network socket."""
from pathlib import Path
from datetime import datetime, timezone
import io
import json
import math
import time
from runtime_config import ROOT, configure


def main():
    configure()
    from recompute_plot import compute_plot, LAYERS
    saved = json.loads((ROOT/'results/vegetation_analysis.json').read_text())
    count = 0
    for layer in LAYERS:
        for previous in saved['layers'][layer]['plots']:
            fresh = compute_plot(ROOT, previous['plot_id'], layer)
            for field in ['stem_count', 'taxon_richness']:
                assert fresh[field] == previous[field]
            assert math.isclose(fresh['shannon'], previous['shannon'], abs_tol=1e-10)
            assert math.isclose(sum(r['relative_abundance'] for r in fresh['species_rows']), 100, abs_tol=1e-8)
            assert all(abs(r['riv']-r['published_riv']) < 1e-5 for r in fresh['species_rows'])
            count += 1
    for invalid in [('NOT_A_PLOT', 'Woody'), ('GMT01-14', 'invalid')]:
        try:
            compute_plot(ROOT, *invalid)
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid plot/stratum was accepted.')

    import web_server as web

    def request(path, post=None, origin='http://127.0.0.1:8896'):
        handler = object.__new__(web.Handler)
        handler.path = path
        handler.headers = {'Host': '127.0.0.1:8896', 'Origin': origin,
                           'X-Landscape-Client': 'local'}
        response = {}
        handler.respond = lambda value, status=200: response.update(value=value, status=status)
        handler.wfile = io.BytesIO()
        handler.send_response = lambda status: response.update(status=status)
        handler.send_header = lambda *args: None
        handler.end_headers = lambda: None
        if post is None:
            handler.do_GET()
        else:
            payload = json.dumps(post).encode()
            handler.headers['Content-Length'] = str(len(payload))
            handler.rfile = io.BytesIO(payload)
            handler.do_POST()
        response['bytes'] = handler.wfile.getvalue()
        return response

    assert request('/api/bootstrap')['value']['project_root'] == str(ROOT)
    assert request('/api/search?q=Rhododendron&group=image')['value']['total'] > 0
    assert request('/api/search?q=Rhododendron&group=text')['value']['total'] > 0
    assert len(request('/api/study')['value']['layers']['Woody']['plots']) == 19
    assert len(request('/api/walk')['value']['plots']) == 19
    assert request('/process.js')['status'] == 200
    assert b'id="process-run"' in request('/')['bytes']
    assert request('/files/../.local-runtime.json')['status'] == 400
    assert request('/api/recompute', {'plot_id': 'GMT01-14'}, origin='http://example.com')['status'] == 403
    started = request('/api/recompute', {'plot_id': 'GMT01-14', 'layer': 'Tree'})
    assert started['status'] == 202
    identifier = started['value']['job_id']
    deadline = time.monotonic()+30
    while web.JOBS[identifier]['status'] == 'running' and time.monotonic() < deadline:
        time.sleep(.05)
    result = request('/api/job?id='+identifier)['value']
    assert result['status'] == 'completed', result
    evidence = result['result']
    assert request('/files/'+evidence['outputs']['manifest'])['status'] == 200
    assert request('/files/'+evidence['outputs']['drawing_png'])['bytes'].startswith(b'\x89PNG')
    assert request('/files/'+evidence['outputs']['audio'])['bytes'].startswith(b'RIFF')
    report = {'status': 'passed', 'checked_at_utc': datetime.now(timezone.utc).isoformat(),
              'plot_stratum_combinations': count, 'request_handlers': 'verified in process',
              'fresh_generation_via_job_endpoint': evidence['run_id'],
              'negative_cases': ['unknown plot', 'unknown stratum', 'cross-origin mutation', 'private-file traversal'],
              'server_socket': 'not tested: execution environment denies local listening sockets',
              'current_blender_connection': 'not verified', 'current_ollama_connection': 'not verified'}
    (ROOT/'results/current_verification.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
