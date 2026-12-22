#!/usr/bin/env python3
"""Offline checks for the field privacy rule, point lookups, statistics, image reads and presets.

tests/fixtures/consent-layer-fields.json holds real field names only, no rows.
Every row value here is planted.
"""
import argparse
import contextlib
import io
import json
import math
from pathlib import Path
from unittest.mock import patch

import cli
import field_policy

CONSENTS = json.loads((Path(__file__).resolve().parents[1] / 'tests/fixtures/consent-layer-fields.json').read_text())
PERSON = 'Planted Person'
ECAN = 'https://gis.ecan.govt.nz/arcgis/rest/services/Public/'
QLDC = 'https://services1.arcgis.com/9YyqaQtDdDR8tupG/arcgis/rest/services/Building_Consents/FeatureServer/0'
AKL_CONSENTS = 'https://mapspublic.aucklandcouncil.govt.nz/arcgis/rest/services/LiveMaps/StormwaterConsents/MapServer/0'
ROADWORKS = 'https://services2.arcgis.com/JkPEgZJGxhSjYOo0/arcgis/rest/services/PJ_Roadworks_MS/FeatureServer/0'
NUTRIENT = ECAN + 'LWRP/MapServer/17'
PLAIN = 'https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/Flood_Plains/FeatureServer/0'
IMAGE = 'https://arcgis.mfe.govt.nz/image/rest/services/Unrestricted/MfE_CMIP6_NZ_Climate_Projections/ImageServer'


def run_cli(argv, fetch):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, 'fetch', fetch), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


def no_network(*args, **kwargs):
    raise AssertionError(f'reached the network: {args[:1]}')


def layer_metadata(url, **extra):
    spec = CONSENTS[url]
    fields = [{'name': n, 'alias': a or n, 'type': 'esriFieldType' + t} for n, a, t in spec['fields']]
    return dict(type='Feature Layer', name=spec['name'], geometryType=spec['geometryType'], maxRecordCount=1000, supportsStatistics=True, fields=fields, **extra)


def leaky_server(url, metadata, regions=('13', '067')):
    """A server that ignores outFields and returns every column, with a person's name in each text or unapproved one."""
    review = cli.REVIEWED_BY_URL.get(cli.layer_key(url))
    approved = {f.lower() for f in review['fields']} if review else set()
    oid = next(f['name'] for f in metadata['fields'] if f['type'] == 'esriFieldTypeOID')
    row = {f['name']: 1 if f['name'] == oid else 'category' if f['name'].lower() in approved else PERSON for f in metadata['fields']}

    def fetch(target, params=None, **kwargs):
        if params is None:
            return metadata
        if target == cli.AREAS_URL:
            return {'features': [{'attributes': {'REGC2025_V1_00': regions[0], 'REGC2025_V1_00_NAME': 'R', 'TA2026_V1_00': regions[1], 'TA2026_V1_00_NAME': 'T'}}]}
        if params.get('returnCountOnly'):
            return {'count': 1}
        if params.get('returnIdsOnly'):
            return {'objectIdFieldName': oid, 'objectIds': [1]}
        if 'outStatistics' in params:
            return {'features': [{'attributes': dict(row, row_count=1)}]}
        assert PERSON not in json.dumps(params)
        requested = {f.lower() for f in params['outFields'].split(',')}
        assert not review or requested <= approved, requested - approved
        if params.get('f') == 'geojson':
            return {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'id': 1, 'geometry': None, 'properties': dict(row)}]}
        return {'features': [{'attributes': dict(row)}]}
    return fetch


def check_names_never_returned():
    for url in CONSENTS:
        metadata = layer_metadata(url)
        server = leaky_server(url, metadata)
        review = cli.REVIEWED_BY_URL[cli.layer_key(url)]
        withheld = [f['name'] for f in metadata['fields'] if f['name'].lower() not in {n.lower() for n in review['fields']}]
        assert withheld, url
        for fmt in ('json', 'geojson', 'csv'):
            for fields in ([], ['--fields', '*'], ['--fields', review['fields'][1]]):
                code, out, err = run_cli(['query', url, '--format', fmt, '--limit', '1', '--json', *fields], server)
                assert code == 0 and PERSON not in out + err, (url, fmt, fields, out[:400], err[:400])
        for argv in (['query', url], ['describe', url, '--json'], ['stats', url, '--json'], ['stats', url, '--group-by', review['fields'][1], '--json'],
                     ['at', url, '--lat', '-43.9', '--lon', '171.7', '--distance', '50', '--json'], ['at', url, '--lat', '-43.9', '--lon', '171.7', '--distance', '50']):
            if url.endswith('MVR_Mar26/FeatureServer/0') and argv[0] == 'at':
                continue
            code, out, err = run_cli(argv, server)
            assert code == 0 and PERSON not in out + err, (argv, out[:400], err[:400])
        # Asking for, filtering on or grouping by a withheld field is refused before any request.
        for name in withheld:
            for argv in (['query', url, '--fields', name], ['query', url, '--where', f"{name} LIKE 'A%'"], ['count', url, '--where', f"UPPER({name}) = 'A'"],
                         ['count', url, '--where', f"1=1 OR {name} IS NOT NULL"], ['stats', url, '--group-by', name], ['stats', url, '--sum', name],
                         ['stats', url, '--where', f"{name} = 'A'"]):
                code, out, err = run_cli(argv, no_network)
                assert code == 2 and 'privacy restriction' in err, (argv, code, out, err)
        for where in ("OBJECTID IN (SELECT 1 FROM x)", "1=1 -- x", "1=1 /* x */", '"a" = 1', "a.b = 1", "1=1; x"):
            assert run_cli(['count', url, '--where', where], no_network)[0] == 2, where
    assert any(u == AKL_CONSENTS for u in CONSENTS) and any('PrincipalOrganisation' in str(v) for v in CONSENTS.values())
    print(f'[PASS] names planted in {len(CONSENTS)} consent, permit and register layers never come back')


def check_unreviewed_refused():
    unreviewed = [ECAN + 'Resource_Consents_Active/MapServer/20', QLDC.replace('Building_Consents', 'Some_Other_Layer'),
                  'https://services1.arcgis.com/kIwRm3UCyRHYbM8a/arcgis/rest/services/Zone_PDP2025/FeatureServer/0',
                  NUTRIENT.split('//')[0] + '//' + 'gispublic.tasman.govt.nz/server/rest/services/OpenData/OpenData_Regulatory/MapServer/1',
                  PLAIN.replace('Flood_Plains', 'Resource_Consents'), PLAIN.replace('Flood_Plains', 'BuildingPermits')]
    for url in unreviewed:
        for argv in (['query', url], ['count', url], ['describe', url], ['stats', url], ['at', url, '--lat', '-43', '--lon', '172']):
            code, out, err = run_cli(argv, no_network)
            assert code == 7 and not out, (argv, code, out, err)
    # An ordinary URL is refused once its metadata shows a consent-like name or a person field.
    base = dict(type='Feature Layer', geometryType='esriGeometryPolygon', supportsStatistics=True, objectIdField='OBJECTID')
    oid = {'name': 'OBJECTID', 'type': 'esriFieldTypeOID'}
    for name, field in (('Discharge Permits', 'X'), ('Water takes', 'X'), ('Assets', 'ConsentHolder'), ('Assets', 'OWNER_NAME'), ('Assets', 'APPLICANTNAMES'),
                        ('Assets', 'Surname'), ('Assets', 'ContactEmail')):
        metadata = dict(base, name=name, fields=[oid, {'name': field, 'type': 'esriFieldTypeString'}])
        for command in ('query', 'count', 'describe', 'stats'):
            code, out, err = run_cli([command, PLAIN, '--json'], lambda url, params=None, **k: metadata if params is None else no_network())
            assert code == 7 and json.loads(out)['error']['reason'] == 'unreviewed_fields', (name, field, command, code, out)
    aliased = dict(base, name='Assets', fields=[oid, {'name': 'F12', 'alias': 'Consent Holder', 'type': 'esriFieldTypeString'}])
    assert run_cli(['count', PLAIN], lambda url, params=None, **k: aliased)[0] == 7
    # Changing the case of a service name must not dodge its review.
    shouted = 'https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/mvr_mar26/FeatureServer/0'
    assert run_cli(['query', shouted, '--fields', 'ENGINE_NUMBER'], no_network)[0] == 2
    print('[PASS] unreviewed, renamed and re-cased layers are refused')


def check_staff_names_hidden():
    fields = [{'name': n, 'type': 'esriFieldTypeOID' if n == 'OBJECTID' else 'esriFieldTypeString'} for n in ('OBJECTID', 'Status', 'created_user', 'Editor', 'ADDED_BY')]
    metadata = dict(type='Feature Layer', name='Flood Plains', geometryType='esriGeometryPolygon', objectIdField='OBJECTID', fields=fields, supportsStatistics=True)
    server = leaky_server(PLAIN, metadata)
    def polite(url, params=None, **kwargs):
        data = server(url, params, **kwargs)
        for f in data.get('features', []) if params else []:
            f.get('attributes', f.get('properties', {}))['Status'] = 'ok'
        return data
    for fmt in ('json', 'geojson', 'csv'):
        code, out, _ = run_cli(['query', PLAIN, '--format', fmt, '--json'], polite)
        assert code == 0 and PERSON not in out and json.loads(out)['withheld_fields'] == ['added_by', 'created_user', 'editor'], out
    described = json.loads(run_cli(['describe', PLAIN, '--json'], polite)[1])['results'][0]
    assert [f['name'] for f in described['fields']] == ['OBJECTID', 'Status'] and 'Editor' in described['withheld_fields']
    for argv in (['--fields', 'editor'], ['--where', "Editor='x'"], ['--where', "Status='it''s' OR CREATED_USER LIKE 'a%'"], ['--where', "Status='x"]):
        assert run_cli(['query', PLAIN, *argv], polite)[0] == 2, argv
    assert run_cli(['query', PLAIN, '--where', "Status = 'Editor'"], polite)[0] == 0
    print('[PASS] staff-name fields are dropped from ordinary layers')


def check_registry():
    allowed_people = {'legal_name'}  # certified hospital organisations
    for record in cli.REVIEWED:
        url = record['source_url']
        org, canonical = cli.validate_url(url, 'service' if record['kind'] == 'image' else 'layer')
        assert canonical == url and org == record['org'] and record['fields'] and record['coverage']['area'] and record['publisher'], url
        assert record.get('licence') or record.get('licence_note'), url
        as_fields = [{'name': f} for f in record['fields']]
        assert not set(field_policy.person_fields(as_fields)) - allowed_people and not field_policy.staff_fields(as_fields), url
        for text in ('description', 'activity_description', 'purpose_desc', 'notes', 'site_name', 'sitename'):
            assert text not in {f.lower() for f in record['fields']} or record['topic'] not in {'water takes', 'resource consents', 'building consents', 'contaminated land'}, (url, text)
    assert len(cli.REVIEWED_BY_URL) == len(cli.REVIEWED)
    for org, info in cli.REGISTRY.items():
        if info.get('reviewed_only'):
            assert any(r['org'] == org for r in cli.REVIEWED), org
    assert not any('porirua' in r.lower() or 'tasman' in r.lower() for i in cli.REGISTRY.values() for r in i['roots'])
    for name, preset in cli.PRESETS.items():
        assert preset['description'] and preset['note'] and preset['layers'], name
        for layer in preset['layers']:
            record = cli.REVIEWED_BY_URL[cli.layer_key(layer['url'])]
            assert layer['distance'] or record['geometry_type'] == 'esriGeometryPolygon', (name, layer)
    listed = cli.execute(cli.parser().parse_args(['layers', '--curated', 'reviewed', '--topic', 'water takes', '--json']))
    assert len(listed['results']) >= 5 and all(r['topic'] == 'water takes' for r in listed['results'])
    print(f'[PASS] {len(cli.REVIEWED)} reviewed layers have safe field lists, a licence record and coverage')


def zone_server(region, found=False, area_error=None, extent=None):
    metadata = {'type': 'Feature Layer', 'name': 'Zones', 'geometryType': 'esriGeometryPolygon', 'extent': extent,
                'fields': [{'name': n, 'type': 'esriFieldTypeOID' if n == 'OBJECTID' else 'esriFieldTypeString'} for n in ('OBJECTID', 'ZONE_NAME', 'ZONE_CLASS', 'ZONE_COLOUR', 'AREA_HA')]}

    def fetch(url, params=None, **kwargs):
        if url == cli.AREAS_URL:
            if area_error:
                raise area_error
            return {'features': [{'attributes': {'REGC2025_V1_00': region, 'REGC2025_V1_00_NAME': 'R', 'TA2026_V1_00': '060', 'TA2026_V1_00_NAME': 'T'}}] if region else []}
        if params is None:
            return metadata
        if params.get('returnCountOnly'):
            return {'count': int(found)}
        if params.get('returnIdsOnly'):
            return {'objectIdFieldName': 'OBJECTID', 'objectIds': [7] if found else []}
        return {'features': [{'attributes': {'OBJECTID': 7, 'ZONE_NAME': 'A', 'ZONE_COLOUR': 'Red'}}]}
    return fetch


def check_point_states():
    at = ['--lat', '-43.9', '--lon', '171.75', '--json']
    def states(server):
        seen = set()
        for argv in (['at', NUTRIENT, *at], ['count', NUTRIENT, *at], ['query', NUTRIENT, *at], ['stats', NUTRIENT, *at]):
            code, out, _ = run_cli(argv, server if argv[0] != 'stats' else lambda url, params=None, **k: {'features': [{'attributes': {'row_count': server(url, {'returnCountOnly': 1})['count']}}]} if params and 'outStatistics' in params else (dict(server(url), supportsStatistics=True) if params is None else server(url, params)))
            data = json.loads(out)
            seen.add((code, data.get('point_status') or (data['results'][0]['point_status'] if data['results'] else None)))
        return seen
    assert states(zone_server('13', found=True)) == {(0, 'feature_found')}
    assert states(zone_server('13')) == {(0, 'no_feature_at_point')}
    assert states(zone_server('14')) == {(0, 'outside_coverage')}
    assert states(zone_server(None)) == {(0, 'outside_coverage')}
    # An empty answer whose coverage cannot be checked is a failure, not "nothing here".
    assert states(zone_server('13', area_error=cli.ClientError('down', 5, 'upstream_http_failure'))) == {(5, 'request_failed')}
    def dead(*args, **kwargs):
        raise cli.ClientError('timed out', 5, 'upstream_http_failure')
    assert states(dead) == {(5, 'request_failed')}
    # Without declared councils the layer's own rectangle decides.
    box = {'xmin': 1700000, 'ymin': 5880000, 'xmax': 1800000, 'ymax': 5980000, 'spatialReference': {'wkid': 2193}}
    for place, extent, expected in ((['-36.85', '174.76'], box, 'no_feature_at_point'), (['-43.5', '172.6'], box, 'outside_coverage'),
                                    (['-43.5', '172.6'], {'xmin': 'NaN', 'ymin': 'NaN', 'xmax': 'NaN', 'ymax': 'NaN'}, 'no_feature_at_point')):
        code, out, _ = run_cli(['count', PLAIN, '--lat', place[0], '--lon', place[1], '--json'], zone_server('02', extent=extent))
        data = json.loads(out)
        assert code == 0 and data['point_status'] == expected and data['coverage_basis'], data
    assert 'not checked' in data['coverage_basis']
    # A publisher's own "not modelled" area counts as outside.
    flood = next(r for r in cli.REVIEWED if r['coverage'].get('not_covered_url') and r['org'] == 'horizons')
    def masked(url, params=None, **kwargs):
        if params and params.get('returnCountOnly'):
            return {'count': int(url == flood['coverage']['not_covered_url'])}
        return zone_server('08')(url, params, **kwargs)
    data = json.loads(run_cli(['count', flood['source_url'], '--lat', '-39.4', '--lon', '175.6', '--json'], masked)[1])
    assert data['point_status'] == 'outside_coverage' and 'not mapped' in data['coverage_basis']
    for bad in (['--lat', '-43'], ['--distance', '10'], ['--lat', '172', '--lon', '-43'], ['--lat', 'nan', '--lon', '172'], ['--lat', '-43', '--lon', '172', '--bbox', '172,-44,173,-43'],
                ['--lat', '-43', '--lon', '172', '--distance', '0'], ['--lat', '-43', '--lon', '172', '--distance', '60000']):
        assert run_cli(['count', NUTRIENT, *bad], no_network)[0] == 2, bad
    toilets = cli.PRESETS['toilets-fountains']['layers'][0]['url']
    code, out, _ = run_cli(['count', toilets, '--lat', '-41.29', '--lon', '174.78', '--json'], lambda url, params=None, **k: {'type': 'Feature Layer', 'geometryType': 'esriGeometryPoint'})
    assert code == 2 and '--distance' in json.loads(out)['error']['message']
    print('[PASS] nothing here, outside coverage and request failed are told apart')


def check_geometry_maths():
    # Christchurch-side point as MfE's own server projected it, 2026-12-22.
    x, y = cli.project(-43.9, 171.7, 2193)
    assert abs(x - 1495598.399) < 0.05 and abs(y - 5138412.505) < 0.05, (x, y)
    assert cli.project(-43.9, 171.7, 27200) is None
    for lat in (-34.4, -47.3):
        ring = json.loads(cli.circle(lat, 172.0, 1000))['rings'][0]
        cx, cy = cli.project(lat, 172.0, 2193)
        points = [cli.project(b, a, 2193) for a, b in ring]
        edges = [abs((p[0] - cx) * (q[1] - cy) - (q[0] - cx) * (p[1] - cy)) / math.dist(p, q) for p, q in zip(points, points[1:])]
        assert ring[0] == ring[-1] and 998 < min(edges) and max(math.dist(p, (cx, cy)) for p in points) < 1006, (min(edges))
    args = argparse.Namespace(where='1=1', bbox=None, lat=-43.9, lon=171.7, distance=500)
    params = cli.filter_params(args, 'ecan')
    assert params['geometryType'] == 'esriGeometryPolygon' and params['inSR'] == 4326 and 'distance' not in params
    print('[PASS] search circle and NZTM projection')


def check_presets():
    down = cli.PRESETS['farm-rule-zones']['layers'][1]['url']
    healthy = zone_server('13', found=True)
    reviewed = {cli.layer_key(l['url']): cli.REVIEWED_BY_URL[cli.layer_key(l['url'])]['fields'] for l in cli.PRESETS['farm-rule-zones']['layers']}
    def one_down(url, params=None, **kwargs):
        if url == down:
            raise cli.ClientError('timed out', 5, 'upstream_http_failure')
        if params is None:
            return {'type': 'Feature Layer', 'name': 'Z', 'geometryType': 'esriGeometryPolygon', 'fields': [{'name': n, 'type': 'esriFieldTypeOID' if n == 'OBJECTID' else 'esriFieldTypeString'} for n in reviewed[cli.layer_key(url)]]}
        return healthy(url, params, **kwargs)
    point = ['--lat', '-43.9', '--lon', '171.75']
    code, out, _ = run_cli(['at', 'farm-rule-zones', *point, '--json'], one_down)
    data = json.loads(out)
    assert code == 0 and [r['point_status'] for r in data['results']] == ['feature_found', 'request_failed', 'feature_found'], data
    assert data['failed_layers'] == 1 and data['complete'] is False and data['results'][1]['error']['code'] == 5
    assert all(r['source_url'] and r['publisher'] and r['retrieved_at'] for r in data['results'])
    assert 'INCOMPLETE' in run_cli(['at', 'farm-rule-zones', *point], one_down)[1]
    # Outside every council in the preset, only the council lookup is sent.
    calls = []
    def elsewhere(url, params=None, **kwargs):
        calls.append(url)
        return zone_server('14')(url, params, **kwargs)
    data = json.loads(run_cli(['at', 'farm-rule-zones', *point, '--json'], elsewhere)[1])
    assert calls == [cli.AREAS_URL] and {r['point_status'] for r in data['results']} == {'outside_coverage'} and data['complete']
    def dead(*args, **kwargs):
        raise cli.ClientError('timed out', 5, 'upstream_http_failure')
    code, out, _ = run_cli(['at', 'farm-rule-zones', *point, '--json'], dead)
    assert code == 5 and json.loads(out)['point_status'] == 'request_failed' and json.loads(out)['results'] == []
    code, out, _ = run_cli(['at', 'no-such-preset', *point, '--json'], no_network)
    assert code == 2 and 'rural-land' in json.loads(out)['error']['message']
    assert {r['preset'] for r in json.loads(run_cli(['presets', '--json'], no_network)[1])['results']} == {'rural-land', 'farm-rule-zones', 'toilets-fountains', 'dog-areas', 'contaminated-land'}
    print('[PASS] presets report failed and uncovered layers separately')


def check_paging():
    ids = list(range(1, 451))
    def paged(url, params=None, **kwargs):
        if params and params.get('returnIdsOnly'):
            return {'objectIdFieldName': 'OBJECTID', 'objectIds': ids}
        if params and 'objectIds' in params:
            return {'features': [{'attributes': {'OBJECTID': int(i), 'ZONE_NAME': 'A'}} for i in params['objectIds'].split(',')]}
        return zone_server('13')(url, params, **kwargs)
    point = ['--lat', '-43.9', '--lon', '171.75', '--json']
    data = json.loads(run_cli(['query', NUTRIENT, *point, '--limit', '450'], paged)[1])
    assert data['feature_count'] == 450 and data['result_offsets'] == [0, 200, 400] and not data['truncated']
    data = json.loads(run_cli(['at', NUTRIENT, *point, '--limit', '5'], paged)[1])['results'][0]
    assert data['matched_count'] == 450 and data['feature_count'] == 5 and data['truncated']
    # A reviewed column that vanished is reported; if all vanish the layer fails.
    def shrunk(url, params=None, **kwargs):
        if params is None:
            return {'type': 'Feature Layer', 'geometryType': 'esriGeometryPolygon', 'fields': [{'name': 'OBJECTID', 'type': 'esriFieldTypeOID'}, {'name': 'ZONE_NAME', 'type': 'esriFieldTypeString'}, {'name': 'NewOwner', 'type': 'esriFieldTypeString'}]}
        if params.get('outFields'):
            assert params['outFields'] == 'OBJECTID,ZONE_NAME'
        return zone_server('13', found=True)(url, params, **kwargs)
    data = json.loads(run_cli(['query', NUTRIENT, *point], shrunk)[1])
    assert 'ZONE_CLASS' in data['warnings'][0] and set(data['results'][0]['attributes']) == {'OBJECTID', 'ZONE_NAME'}
    renamed = lambda url, params=None, **k: {'type': 'Feature Layer', 'geometryType': 'esriGeometryPolygon', 'fields': [{'name': 'Other', 'type': 'esriFieldTypeString'}]} if params is None else {'objectIds': [1]}
    assert run_cli(['query', NUTRIENT, *point], renamed)[0] == 6
    print('[PASS] paging, truncation and vanished columns are reported')


def check_stats():
    metadata = layer_metadata(QLDC)
    sent = []
    def server(groups, cut=False):
        def fetch(url, params=None, **kwargs):
            if params is None:
                return metadata
            if params.get('returnCountOnly'):
                return {'count': 99}
            sent.append(params)
            return {'features': [{'attributes': dict(g)} for g in groups], **({'exceededTransferLimit': True} if cut else {})}
        return fetch
    rows = [{'ROW_COUNT': 5, 'SUM_0': 10.5, 'RAM_YEAR': 2026}, {'ROW_COUNT': 2, 'SUM_0': None, 'RAM_YEAR': None}]
    code, out, _ = run_cli(['stats', QLDC, '--group-by', 'ram_year', '--sum', 'estimated_cost', '--top', '1', '--json'], server(rows))
    data = json.loads(out)
    assert code == 0 and data['results'] == [{'group': {'RAM_YEAR': 2026}, 'count': 5, 'sums': {'ESTIMATED_COST': 10.5}}], data
    assert data['matched_count'] == 7 and data['group_count'] == 2 and data['truncated'] and not data['incomplete'] and 'rows, not consents' in data['warnings'][0]
    assert sent[-1]['groupByFieldsForStatistics'] == 'RAM_YEAR' and sent[-1]['orderByFields'] == 'sum_0 DESC'
    data = json.loads(run_cli(['stats', QLDC, '--group-by', 'RAM_YEAR', '--json'], server(rows, cut=True))[1])
    assert data['incomplete'] and data['truncated'] and data['group_count'] is None and data['matched_count'] == 99 and data['truncation_reasons']
    assert run_cli(['stats', QLDC, '--sum', 'STATUS'], server(rows))[0] == 2
    assert run_cli(['stats', QLDC, '--group-by', '*'], server(rows))[0] == 2
    assert run_cli(['stats', QLDC, '--group-by', 'RAM_YEAR'], server([{'ROW_COUNT': 5}]))[0] == 6
    # One Canterbury consent fills hundreds of rows, so adding its volume up would be badly wrong.
    takes = ECAN + 'Resource_Consents_Active/MapServer/4'
    code, out, _ = run_cli(['stats', takes, '--sum', 'MaxRate', '--json'], lambda url, params=None, **k: layer_metadata(takes) if params is None else no_network())
    assert code == 7 and json.loads(out)['error']['reason'] == 'sum_would_double_count'
    plain = dict(metadata, supportsStatistics=False)
    assert run_cli(['stats', QLDC], lambda url, params=None, **k: plain if params is None else no_network())[0] == 7
    print('[PASS] server-side counts, sums, groups and their limits')


def check_images():
    metadata = {'bandCount': 1, 'maxRecordCount': 1000, 'name': 'CMIP6', 'fields': [{'name': 'variable_name', 'type': 'esriFieldTypeString'}],
                'extent': {'xmin': 992520, 'ymin': 4734420, 'xmax': 2109753, 'ymax': 6199237, 'spatialReference': {'wkid': 2193}}}
    def server(reply):
        def fetch(url, params=None, kind='layer', operation=None, **kwargs):
            if params is None:
                return metadata
            shape = json.loads(params['geometry'])
            # Without this the server silently answers NoData.
            assert operation == 'identify' and kind == 'service' and shape == {'x': 171.7, 'y': -43.9, 'spatialReference': {'wkid': 4326}} or shape['x'] == 151.2
            return reply
        return fetch
    item = lambda **a: {'attributes': dict(a, Creator=PERSON)}
    here = ['identify', IMAGE, '--lat', '-43.9', '--lon', '171.7', '--json']
    reply = {'value': '-12.5', 'properties': {'Values': ['-12.5', 'NoData', '9']}, 'catalogItems': {'features': [item(variable_name='FD', Category=1), item(variable_name='TX', Category=1), item(variable_name='FD', Category=2)]}}
    code, out, _ = run_cli([*here, '--where', "variable_name = 'FD'"], server(reply))
    data = json.loads(out)
    assert code == 0 and data['results'] == [{'value': -12.5, 'raster': {'variable_name': 'FD'}}] and data['point_status'] == 'value_found' and PERSON not in out, data
    empty = {'value': 'NoData', 'properties': None, 'catalogItems': None}
    data = json.loads(run_cli([*here, '--where', "variable_name = 'X'"], server(empty))[1])
    assert data['results'] == [] and data['point_status'] == 'no_value_at_point' and 'No raster matched' in data['note']
    sydney = ['identify', IMAGE, '--lat', '-33.8', '--lon', '151.2', '--json']
    assert json.loads(run_cli(sydney, server(empty))[1])['point_status'] == 'outside_coverage'
    crooked = dict(reply, properties={'Values': ['1']})
    assert run_cli(here, server(crooked))[0] == 6 and run_cli(here, server({'value': 'purple'}))[0] == 6 and run_cli(here, server({}))[0] == 6
    assert run_cli([*here, '--where', "Creator = 'x'"], no_network)[0] == 2
    assert run_cli(['identify', NUTRIENT, '--lat', '-43', '--lon', '172'], no_network)[0] == 7
    print('[PASS] image values, NoData, out-of-range points and mismatched rasters')


def check_places():
    plain, where = cli.place_filter('Taupo')
    assert plain == 'taupo' and "name LIKE '%taupo%'" in where and "name LIKE '%taupō%'" in where
    assert cli.place_filter('Taupō') == (plain, where) and "o''neill" in cli.place_filter("O'Neill")[1]
    for bad in ('ab', '100%', 'a_b_c', "x'; --%"):
        assert run_cli(['places', bad], no_network)[0] == 2, bad
    names = ['Lake Taupō', 'Taupō Bay', 'Taupō', 'Taupiri']
    def server(url, params=None, **kwargs):
        if params is None:
            return {'type': 'Feature Layer', 'name': 'NZ Place Names', 'objectIdField': 'OBJECTID', 'geometryType': 'esriGeometryPoint', 'fields': [{'name': 'OBJECTID', 'type': 'esriFieldTypeOID'}]}
        if params.get('returnIdsOnly'):
            return {'objectIds': [1, 2, 3, 4]}
        return {'features': [{'attributes': {'OBJECTID': i + 1, 'name': n, 'status': 'Official Approved'}} for i, n in enumerate(names)]}
    data = json.loads(run_cli(['places', 'taupo', '--limit', '2', '--json'], server)[1])
    assert [r['name'] for r in data['results']] == ['Taupō', 'Taupō Bay'] and data['matched_count'] == 3 and data['truncated']
    print('[PASS] place names match with or without macrons')


def run():
    for check in (check_names_never_returned, check_unreviewed_refused, check_staff_names_hidden, check_registry, check_point_states,
                  check_geometry_maths, check_presets, check_paging, check_stats, check_images, check_places):
        check()
        cli.ACTIVE_BUDGET = None


if __name__ == '__main__':
    run()
