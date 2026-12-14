#!/usr/bin/env python3
"""Deterministic source parsers, spatial semantics, provenance and error contracts."""
from __future__ import annotations

import argparse
import copy
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'lib'))
from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402
import rivermaps  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / 'tests' / 'fixtures'


def fixture_checks():
    page = cli.parse_products((FIXTURES / 'products.html').read_text())
    assert page['total'] == 2 and page['page'] == 1 and len(page['products']) == 2
    hourly = cli.product_record({**page['products'][0], 'source_url': cli.SOURCE_URL}, 'hourly_series_metadata')
    assert hourly['station'] == '99901' and hourly['parameter'] == 'River flow [m3/s]'
    assert hourly['geometry']['coordinates'] == [174.75, -36.91]
    assert hourly['latest_data'] == '2026-01-02T00:00:00.000Z'
    assert hourly['latest_data'] != hourly['catalogue_updated_at']
    assert hourly['observations_available'] is False
    flood = cli.product_record({**page['products'][1], 'source_url': cli.FLOOD_URL}, 'flood_product_metadata')
    assert flood['geometry_role'] == 'product_coverage_bbox' and not flood['hazard_values_available']
    assert flood['latest_data'] == '2026-02-01T00:00:00.000Z'
    print('[PASS] fixture public Astro catalogue, hourly dates and flood coverage labels')

    for html in ('<html>Unavailable</html>', '<astro-island component-url="/_astro/SubcategoriesMain.x.js" props="{}">'):
        try:
            cli.parse_products(html)
        except cli.Failure as exc:
            assert exc.code == 6
        else:
            raise AssertionError('missing catalogue must fail, not return an empty success')
    with patch.object(cli, 'fetch', return_value='irrelevant'), patch.object(cli, 'parse_products', side_effect=[
            {'products': page['products'][:1], 'page': 1, 'total': 2},
            {'products': page['products'][1:], 'page': 2, 'total': 2}]):
        rows, total = cli.product_listing(cli.SOURCE_URL)
        assert total == 2 and len(rows) == 2 and rows[1]['source_url'].endswith('page=2')
    with patch.object(cli, 'fetch', return_value='irrelevant'), patch.object(cli, 'parse_products', side_effect=[
            {'products': page['products'][:1], 'page': 1, 'total': 2},
            {'products': page['products'][:1], 'page': 2, 'total': 2}]):
        try:
            cli.product_listing(cli.SOURCE_URL)
        except cli.Failure as exc:
            assert exc.code == 6
        else:
            raise AssertionError('duplicate pagination must fail')
    print('[PASS] fixture paging completeness and changed-source failures')

    regional = json.loads((FIXTURES / 'regions.json').read_text())
    with patch.object(cli, 'fetch', return_value=regional):
        geometry, url = cli.region_geometry('Auckland')
        assert 'regional_council_gen' in url
        assert cli.in_region([174.75, -36.91], geometry)
        assert not cli.in_region([174.71, -36.94], geometry), 'holes excluded'
        assert not cli.in_region([170, -40], geometry)
        def add_z(coords):
            if coords and isinstance(coords[0], (int, float)):
                return [coords[0], coords[1], 12.5]
            return [add_z(item) for item in coords]

        geometry_3d = {'type': geometry['type'], 'coordinates': add_z(geometry['coordinates'])}
        assert cli.in_region([174.75, -36.91, 5.0], geometry_3d), '3D GeoJSON coordinates must work'
        assert not cli.in_region([174.71, -36.94, 5.0], geometry_3d), '3D holes must still be excluded'
        assert not cli.in_region([170, -40, 0.0], geometry_3d)
    assert cli.intersects_bbox(hourly['geometry'], (174.7, -37, 174.8, -36.9))
    assert not cli.intersects_bbox(hourly['geometry'], (170, -45, 171, -44))
    assert cli.region_name('Manawatū-Whanganui') == 'Manawatu-Whanganui'
    assert cli.region_name('Manawatu-Wanganui') == 'Manawatu-Whanganui'
    for value in ('0,0,0,1', 'nan,0,1,1', '170,-91,171,-90', '179,-40,-179,-39', '1,2,3'):
        try:
            cli.build_parser().parse_args(['stations', '--bbox=' + value])
        except cli.InputError:
            pass
        else:
            raise AssertionError('invalid box accepted: ' + value)
    print('[PASS] fixture bbox validation, region membership and polygon holes')

    for malformed in (None, {'coordinates': regional['features'][0]['geometry']['coordinates']}):
        boundary = copy.deepcopy(regional)
        boundary['features'][0]['geometry'] = malformed
        out = StringIO()
        with patch.object(cli, 'product_listing', return_value=([
                {**page['products'][0], 'source_url': cli.SOURCE_URL}], 1)), \
                patch.object(cli, 'fetch', return_value=boundary), redirect_stdout(out):
            assert cli.main(['stations', '--region', 'Auckland', '--json']) == 6
        result = json.loads(out.getvalue())
        assert result['results'] == [] and result['error']['code'] == 6
    for row in ({}, {'metadata': None},
                {**page['products'][0], 'metadata': {**page['products'][0]['metadata'], 'title': None}}):
        out = StringIO()
        with patch.object(cli, 'product_listing', return_value=([row], 1)), redirect_stdout(out):
            assert cli.main(['stations', '--json']) == 6
        result = json.loads(out.getvalue())
        assert result['results'] == [] and result['error']['code'] == 6
        assert result['error']['message'].startswith('source schema failure:')
    print('[PASS] fixture null/missing boundary geometry and malformed source fields return exit-6 JSON')

    data = json.loads((FIXTURES / 'fpat.json').read_text())
    features, total = cli.parse_features(data)
    assert total == 2 and len(features) == 1 and features[0]['properties']['structure_type'] == 'Culvert'
    url = cli.wfs_query(cli.WFS_URL, 'fpat:fpat_surveys', count=3, bbox=(174.6, -37, 174.9, -36.7), start=2)
    params = parse_qs(urlparse(url).query)
    assert params['bbox'] == ['174.6,-37,174.9,-36.7,urn:ogc:def:crs:OGC:1.3:CRS84']
    assert params['count'] == ['3'] and params['startIndex'] == ['2'] and params['sortBy'] == ['id']
    with patch.object(cli, 'fetch', return_value=data):
        result = cli.cmd_fish(SimpleNamespace(limit=1, offset=0, bbox=None, format='geojson'))
        assert result['type'] == 'FeatureCollection' and result['meta']['truncated']
        assert 'latest_data' not in result['meta'], 'WFS response time is not data freshness'
        assert result['features'][0]['geometry']['coordinates'] == [174.75, -36.91]
    invalid = copy.deepcopy(data)
    invalid['features'][0]['geometry']['coordinates'] = [-36.91, 174.75]
    try:
        cli.parse_features(invalid)
    except cli.Failure as exc:
        assert exc.code == 6
    else:
        raise AssertionError('invalid WGS84 latitude must fail')
    print('[PASS] fixture WFS parsing, explicit axes, pagination and freshness')

    transport = json.loads((FIXTURES / 'rivermaps.json').read_text())
    decoded = rivermaps.frames(transport['frame'])
    call = decoded[0]['custom']['leaflet-calls']['calls'][0]
    predictions, matched = rivermaps.parse_polylines(call, 'Mean Flow')
    assert matched and len(predictions) == 1
    assert predictions[0]['nzsegment'] == 9999999 and predictions[0]['value'] == 0.123
    assert predictions[0]['units'] == 'cumecs'
    assert predictions[0]['geometry']['coordinates'][0][0] == [174.7, -36.9]
    assert rivermaps.distance_km((174.71, -36.91), predictions[0]['geometry']) < 0.0001
    assert not rivermaps.parse_polylines(call, 'MALF')[1]
    grouped = copy.deepcopy(call)
    grouped['args'][4][0] = grouped['args'][4][0].replace('0.123', '1,234.500')
    assert rivermaps.parse_polylines(grouped, 'Mean Flow')[0][0]['value'] == 1234.5
    month = copy.deepcopy(call)
    month['args'][4] = ['nzsegment: 9999999<br>Catchment: Synthetic Creek<br>Month lowest mean flow: April ' ]
    assert rivermaps.parse_polylines(month, 'Month lowest mean flow')[0][0]['value'] == 'April'
    with patch.object(rivermaps, 'query', return_value=(predictions, 'Synthetic mean flow description', 'Stream order ≥ 1')):
        result = cli.cmd_rivers(SimpleNamespace(near=(174.71, -36.91), bbox=None, radius_km=5,
                                               metric='Mean Flow', limit=1, format='geojson'))
        assert len(result['features']) == 1
        assert result['meta']['data_kind'] == 'static_modelled_river_metric'
        assert 'latest_data' not in result['meta']
        human_out = StringIO()
        with redirect_stdout(human_out):
            assert cli.main(['rivers', '--near', '174.71,-36.91', '--limit', '1']) == 0
        lines = [line for line in human_out.getvalue().splitlines() if line.strip()]
        assert any('9999999' in line and 'Synthetic Creek' in line and '0.123' in line for line in lines), (
            f'rivers human output missing segment data: {human_out.getvalue()!r}'
        )
    invalid_call = copy.deepcopy(call)
    invalid_call['args'][1] = ['1']
    try:
        rivermaps.parse_polylines(invalid_call, 'Mean Flow')
    except rivermaps.RiverMapsError as exc:
        assert exc.code == 6
    else:
        raise AssertionError('reach ID mismatch must fail')
    print('[PASS] fixture River Maps transport, predictions, geometry and nearby ranking')
    def frame(message):
        return 'a' + json.dumps(['0|m|' + json.dumps(message)])
    first = {'values': {'ui_selectedvariable': {'html': '<option value="Mean Flow">Mean Flow</option>'}},
             'custom': {'leaflet-calls': {'calls': [{'method': 'addControl', 'args': ['Stream order ≥ 7']}]}}}
    stale = {'values': {'variableDescription_Hydro': 'Synthetic mean flow (cumecs)'},
             'custom': {'leaflet-calls': {'calls': [call, {'method': 'addControl', 'args': ['Stream order ≥ 7']}]}}}
    final = {'custom': {'leaflet-calls': {'calls': [{'method': 'clearGroup', 'args': ['MapLines']},
                                                  call, {'method': 'addControl', 'args': ['Stream order ≥ 1']}]}}}
    with patch.object(rivermaps.nzfetch, 'fetch_text', side_effect=['o', '', frame(first), '', frame(stale), frame(final), '']) as fetch_mock:
        actual, description, visibility = rivermaps.query((174.6, -37, 174.9, -36.7))
        assert len(actual) == 1 and visibility == 'Stream order ≥ 1'
        assert description == 'Synthetic mean flow (cumecs)'
        requests = fetch_mock.call_args_list
        assert all(req.kwargs['method'] == 'POST' and 0 < req.kwargs['timeout'] <=
                   (30 if req.args[0].endswith('/xhr') else 10) for req in requests)
        updates = json.loads(requests[3].kwargs['data'])[0]
        assert 'SelectedVariable' in updates and 'HydroMap_bounds' in updates
        assert '|c|' in json.loads(requests[-1].kwargs['data'])[0], 'session must close'
    print('[PASS] fixture River Maps query ignores stale map, respects timeouts and closes session')

    for errors, elapsed, succeeds, expected_polls in (
            ([rivermaps.nzfetch.FetchError('network error: timed out')], 30, True, 4),
            ([rivermaps.nzfetch.FetchError('network error: timed out')] * 2, 30, False, 3),
            ([rivermaps.nzfetch.FetchError('network error: connection reset')], 0, False, 2),
            ([rivermaps.nzfetch.FetchError('network error: timed out')], 50, False, 2)):
        clock = [0]
        responses = iter(['o', '', frame(first), '', *errors, frame(stale), frame(final), ''])
        def fetch_response(url, **kwargs):
            if b'|c|' in kwargs['data']:
                return ''
            response = next(responses)
            if isinstance(response, Exception):
                clock[0] += elapsed
                raise response
            return response
        with patch.object(rivermaps.time, 'monotonic', side_effect=lambda: clock[0]), \
                patch.object(rivermaps.nzfetch, 'fetch_text', side_effect=fetch_response) as fetch_mock:
            try:
                actual, _, visibility = rivermaps.query((174.6, -37, 174.9, -36.7))
            except rivermaps.RiverMapsError as exc:
                assert not succeeds and exc.code == 5
            else:
                assert succeeds and len(actual) == 1 and visibility == 'Stream order ≥ 1'
            polls = [req for req in fetch_mock.call_args_list if req.args[0].endswith('/xhr')]
            assert len(polls) == expected_polls + 1  # includes the opening request
            assert polls[2].kwargs['timeout'] == 30
            if succeeds:
                assert polls[3].kwargs['timeout'] == 20, 'retry must use remaining deadline'
                assert polls[2].args == polls[3].args, 'retry the same poll, not a new session'
            assert b'|c|' in fetch_mock.call_args_list[-1].kwargs['data']
    print('[PASS] fixture River Maps retries one timed-out poll within deadline, fails other errors and closes session')


    for argv, code in [(['flow', '--station', '99901', '--json'], 4),
                       (['flow', '--station', '99901', '--from', '2026-02-02', '--to', '2026-01-01', '--json'], 2),
                       (['flow', '--station', 'x', '--json'], 2),
                       (['flow', '--station', '99901', '--from', '2026-02-02T00:00:00', '--json'], 2),
                       (['fish-passage', '--limit', '0', '--json'], 2),
                       (['fish-passage', '--offset', '-1', '--json'], 2),
                       (['stations', '--bbox=nan,0,1,1', '--format=geojson'], 2),
                       (['rivers', '--near', 'nan,-36.9', '--json'], 2),
                       (['rivers', '--near', '174.7,-36.9', '--radius-km', 'nan', '--json'], 2)]:
        out = StringIO()
        with patch.object(cli, 'fetch', side_effect=AssertionError('must reject before network')), redirect_stdout(out):
            assert cli.main(argv) == code
        result = json.loads(out.getvalue())
        assert result['results'] == [] and result['error']['code'] == code
        assert result['meta']['source_url'] and result['meta']['publisher'] and result['meta']['retrieved_at'].endswith('Z')
    with patch.object(cli.nzfetch, 'fetch_json', side_effect=cli.nzfetch.RateLimited('test', retry_after='17')):
        try:
            cli.fetch(cli.WFS_URL)
        except cli.Failure as exc:
            assert exc.code == 4 and exc.retry_after == '17'
        else:
            raise AssertionError('rate limiting must fail')
    with patch.object(cli.nzfetch, 'fetch_json', side_effect=AssertionError('unexpected network')):
        try:
            cli.fetch('http://' + 'localhost' + '/')
        except cli.Failure as exc:
            assert exc.code == 2
        else:
            raise AssertionError('host outside allowlist must fail')
    sources = cli.cmd_sources(None)
    assert len(sources['results']) == 4
    assert all(row['source_url'] and row['publisher'] and row['retrieved_at'].endswith('Z') and row['licence'] for row in sources['results'])
    print('[PASS] fixture gates, errors, provenance, Retry-After and outbound host bounds')


def run_cli(argv):
    out, err = StringIO(), StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


def record_lines(stdout):
    """Human output lines after the warning and the 'N record(s) from' header."""
    lines = stdout.splitlines()
    header = next(i for i, line in enumerate(lines) if ' record(s) from ' in line)
    return lines[header + 1:]


def human_output_regressions():
    """Each command renders its own record shape; review #384 probe rows plus nearby inputs."""
    transport = json.loads((FIXTURES / 'rivermaps.json').read_text())
    call = rivermaps.frames(transport['frame'])[0]['custom']['leaflet-calls']['calls'][0]

    def tooltip(text):
        changed = copy.deepcopy(call)
        changed['args'][4] = [text]
        return changed

    def rivers(metric, changed_call, extra=()):
        def query(bbox, chosen):
            assert chosen == metric
            return rivermaps.parse_polylines(changed_call, chosen)[0], 'Synthetic description', 'Stream order ≥ 1'
        with patch.object(rivermaps, 'query', side_effect=query):
            return run_cli(['rivers', '--near', '174.71,-36.91', '--limit', '1', '--metric', metric, *extra])

    # Row 1: fixture prediction renders a populated rivers line.
    code, out, err = rivers('Mean Flow', call)
    assert code == 0 and record_lines(out) == ['nzsegment 9999999 | Synthetic Creek | Mean Flow: 0.123 cumecs | 0.0 km'], out
    # Row 5: zero is a value, not a blank.
    code, out, _ = rivers('Mean Flow', tooltip('nzsegment: 9999999<br>Catchment: Synthetic Creek<br>Mean Flow: 0 cumecs'))
    assert code == 0 and record_lines(out) == ['nzsegment 9999999 | Synthetic Creek | Mean Flow: 0.0 cumecs | 0.0 km'], out
    # Row 6: categorical month metric has no units.
    code, out, _ = rivers('Month lowest mean flow', tooltip(
        'nzsegment: 9999999<br>Catchment: Synthetic Creek<br>Month lowest mean flow: April'))
    assert code == 0 and record_lines(out) == [
        'nzsegment 9999999 | Synthetic Creek | Month lowest mean flow: April | 0.0 km'], out
    # Row 7: NaN tooltip becomes None and renders N/A.
    code, out, _ = rivers('Mean Flow', tooltip('nzsegment: 9999999<br>Catchment: Synthetic Creek<br>Mean Flow: NaN cumecs'))
    assert code == 0 and record_lines(out) == ['nzsegment 9999999 | Synthetic Creek | Mean Flow: N/A cumecs | 0.0 km'], out
    # Row 8: empty catchment is omitted.
    code, out, _ = rivers('Mean Flow', tooltip('nzsegment: 9999999<br>Catchment: <br>Mean Flow: 0.5 cumecs'))
    assert code == 0 and record_lines(out) == ['nzsegment 9999999 | Mean Flow: 0.5 cumecs | 0.0 km'], out
    # Nearby: other numeric metrics and grouped thousands.
    code, out, _ = rivers('MALF', tooltip('nzsegment: 9999999<br>Catchment: Synthetic Creek<br>MALF: 1,234.5 cumecs'))
    assert code == 0 and record_lines(out) == ['nzsegment 9999999 | Synthetic Creek | MALF: 1234.5 cumecs | 0.0 km'], out
    code, out, _ = rivers('FRE3', tooltip('nzsegment: 9999999<br>Catchment: Synthetic Creek<br>FRE3: 12'))
    assert code == 0 and record_lines(out) == ['nzsegment 9999999 | Synthetic Creek | FRE3: 12.0 | 0.0 km'], out
    # Rows 11-12: non-finite or non-numeric tooltip values exit 6 without a traceback.
    for raw in ('Inf', '1e400', 'abc'):
        changed = tooltip(f'nzsegment: 9999999<br>Catchment: Synthetic Creek<br>Mean Flow: {raw} cumecs')
        for extra in ((), ('--json',)):
            code, out, err = rivers('Mean Flow', changed, extra)
            assert code == 6 and 'Traceback' not in out + err, (raw, extra, out, err)
            if extra:
                assert json.loads(out)['error']['code'] == 6
    # Row 9: 3D MultiLineString geometry renders a normal line.
    base = rivermaps.parse_polylines(call, 'Mean Flow')[0][0]
    row3d = {**base, 'geometry': {'type': 'MultiLineString',
                                  'coordinates': [[[174.7, -36.9, 3.0], [174.72, -36.92, 4.0]]]}}
    with patch.object(rivermaps, 'query', return_value=([row3d], 'd', 'v')):
        code, out, _ = run_cli(['rivers', '--near', '174.71,-36.91', '--limit', '1'])
    assert code == 0 and record_lines(out) == ['nzsegment 9999999 | Synthetic Creek | Mean Flow: 0.123 cumecs | 0.0 km'], out
    # Row 13: a NaN reaching JSON output exits 6 with valid JSON instead of a traceback.
    with patch.object(rivermaps, 'query', return_value=([{**base, 'value': float('nan')}], 'd', 'v')):
        code, out, err = run_cli(['rivers', '--near', '174.71,-36.91', '--json'])
    assert code == 6 and 'Traceback' not in err and json.loads(out)['error']['code'] == 6, (out, err)
    print('[PASS] fixture rivers human rendering, values, catchment, 3D geometry and non-finite exits')

    # Row 10: fish-passage surveys carry nzsegment but must use the survey renderer.
    fpat = json.loads((FIXTURES / 'fpat.json').read_text())
    with patch.object(cli, 'fetch', return_value=fpat):
        code, out, err = run_cli(['fish-passage', '--bbox', '174.6,-37,174.9,-36.7'])
    assert code == 0 and record_lines(out) == ['999999 | Culvert | 2026-01-02T00:00:00Z'], out
    assert 'nzsegment' not in out and 'N/A' not in out
    # Nearby: survey with value/units/catchment-like fields still uses survey fields only.
    odd = copy.deepcopy(fpat)
    odd['features'][0]['properties'].update(value=None, units='cumecs', catchment='X', metric='Mean Flow',
                                            id=123, structure_type='Ford', recorded_date='2025-05-06')
    with patch.object(cli, 'fetch', return_value=odd):
        code, out, _ = run_cli(['fish-passage', '--limit', '1'])
    assert code == 0 and record_lines(out) == ['123 | Ford | 2025-05-06'], out
    # Nearby: survey without nzsegment.
    plain = copy.deepcopy(fpat)
    del plain['features'][0]['properties']['nzsegment']
    with patch.object(cli, 'fetch', return_value=plain):
        code, out, _ = run_cli(['fish-passage'])
    assert code == 0 and record_lines(out) == ['999999 | Culvert | 2026-01-02T00:00:00Z'], out

    # Stations, flood-hazard and sources keep their catalogue renderers.
    page = cli.parse_products((FIXTURES / 'products.html').read_text())
    with patch.object(cli, 'product_listing', return_value=([{**page['products'][0], 'source_url': cli.SOURCE_URL}], 1)):
        code, out, _ = run_cli(['stations'])
    station = cli.product_record({**page['products'][0], 'source_url': cli.SOURCE_URL}, 'hourly_series_metadata')
    assert code == 0 and record_lines(out) == [f"{station['station']} | {station['title']}"], out
    flood_row = {**page['products'][1], 'source_url': cli.FLOOD_URL}
    flood = cli.product_record(flood_row, 'flood_product_metadata')
    with patch.object(cli, 'product_listing', return_value=([flood_row], 1)):
        code, out, _ = run_cli(['flood-hazard', '--region', flood['region']])
    assert code == 0 and record_lines(out) == [flood['title']], out
    code, out, _ = run_cli(['sources'])
    assert code == 0 and record_lines(out)[2] == 'flood-hazard | public_metadata_account_gated_download', out
    print('[PASS] fixture fish-passage, stations, flood and sources human renderers are per command')

    # Rows 2-4: 2D and 3D rings.
    square = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]
    square3d = [[x, y, 7.5] for x, y in square]
    assert cli.in_ring(5, 5, square3d) is True
    assert cli.in_ring(15, 5, square3d) is False
    assert cli.in_ring(5, 5, square) is True
    # Row 14: a short boundary coordinate exits 6 rather than a traceback.
    regional = json.loads((FIXTURES / 'regions.json').read_text())
    regional['features'][0]['geometry']['coordinates'][0][0][0] = [174]
    with patch.object(cli, 'product_listing', return_value=([{**page['products'][0], 'source_url': cli.SOURCE_URL}], 1)), \
            patch.object(cli, 'positions', return_value=[[174.75, -36.91]]), patch.object(cli, 'fetch', return_value=regional):
        code, out, err = run_cli(['stations', '--region', 'Auckland', '--json'])
    assert code == 6 and 'Traceback' not in err and json.loads(out)['error']['code'] == 6, (out, err)
    print('[PASS] fixture 2D/3D rings and malformed boundary coordinates')


if __name__ == '__main__':
    try:
        fixture_checks()
        human_output_regressions()
    except Exception as exc:
        print(f'[FAIL] fixture NIWA freshwater contract: {exc}')
        raise SystemExit(1)
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
