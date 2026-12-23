#!/usr/bin/env python3
"""Offline checks for open fields, review notes, exclusions, point lookups, statistics, image reads and presets.

tests/fixtures/consent-layer-fields.json holds real field names only, no rows.
Every row value here is planted, and the planted name is invented.
"""
import argparse
import contextlib
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import http.client
import io
import json
import math
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import cli
import field_policy

CONSENTS = json.loads((Path(__file__).resolve().parents[1] / 'tests/fixtures/consent-layer-fields.json').read_text())
PERSON = 'Planted Person'
VEHICLE = 'PLANTED-VIN-0001'
ECAN = 'https://gis.ecan.govt.nz/arcgis/rest/services/Public/'
QLDC = 'https://services1.arcgis.com/9YyqaQtDdDR8tupG/arcgis/rest/services/Building_Consents/FeatureServer/0'
AKL_CONSENTS = 'https://mapspublic.aucklandcouncil.govt.nz/arcgis/rest/services/LiveMaps/StormwaterConsents/MapServer/0'
ROADWORKS = 'https://services2.arcgis.com/JkPEgZJGxhSjYOo0/arcgis/rest/services/PJ_Roadworks_MS/FeatureServer/0'
MVR = 'https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/MVR_Mar26/FeatureServer/0'
NUTRIENT = ECAN + 'LWRP/MapServer/17'
PLAIN = 'https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/Flood_Plains/FeatureServer/0'
IMAGE = 'https://arcgis.mfe.govt.nz/image/rest/services/Unrestricted/MfE_CMIP6_NZ_Climate_Projections/ImageServer'
TASMAN = 'https://gispublic.tasman.govt.nz/server/rest/services/OpenData/'
PORIRUA_ZONES = 'https://services1.arcgis.com/kIwRm3UCyRHYbM8a/arcgis/rest/services/Zone_PDP2025/FeatureServer/0'
# A field that holds a holder's, applicant's or contact's name, per layer, judged from the real field names.
NAMED = re.compile(r'holder|applicant|client_name|^contact$|authorisationname|ath_name|principalorganisation|sitename|site_name', re.I)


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


def planted_server(url, metadata, regions=('13', '067'), sent=None):
    """A server that ignores outFields and returns every column: an invented name in name fields, a planted VIN in vehicle identifiers."""
    oid = next(f['name'] for f in metadata['fields'] if f['type'] == 'esriFieldTypeOID')
    vehicle = {f['name'].lower() for f in metadata['fields'] if re.fullmatch(r'vin\d*|chassis\d*|engine_?no|engine_number', f['name'], re.I)}
    row = {f['name']: 1 if f['name'] == oid else VEHICLE if f['name'].lower() in vehicle else PERSON if NAMED.search(f['name']) else 'category'
           for f in metadata['fields']}

    def fetch(target, params=None, **kwargs):
        if params is None:
            return metadata
        if sent is not None:
            sent.append(params)
        if target == cli.AREAS_URL:
            return {'features': [{'attributes': {'REGC2025_V1_00': regions[0], 'REGC2025_V1_00_NAME': 'R', 'TA2026_V1_00': regions[1], 'TA2026_V1_00_NAME': 'T'}}]}
        if params.get('returnCountOnly'):
            return {'count': 1}
        if params.get('returnIdsOnly'):
            return {'objectIdFieldName': oid, 'objectIds': [1]}
        if 'outStatistics' in params:
            return {'features': [{'attributes': dict(row, row_count=1)}]}
        if params.get('f') == 'geojson':
            return {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'id': 1, 'geometry': None, 'properties': dict(row)}]}
        return {'features': [{'attributes': dict(row)}]}
    return fetch


def check_public_names_returned():
    named_layers = 0
    for url in CONSENTS:
        metadata = layer_metadata(url)
        server = planted_server(url, metadata)
        names = [f['name'] for f in metadata['fields'] if NAMED.search(f['name'])]
        for fmt in ('json', 'geojson', 'csv'):
            for fields in ([], ['--fields', '*']):
                code, out, err = run_cli(['query', url, '--format', fmt, '--limit', '1', '--json', *fields], server)
                assert code == 0 and (PERSON in out) == bool(names) and VEHICLE not in out + err, (url, fmt, fields, out[:400], err[:400])
        for argv in (['describe', url, '--json'], ['stats', url, '--json'], ['at', url, '--lat', '-43.9', '--lon', '171.7', '--distance', '50', '--json']):
            if url == MVR and argv[0] == 'at':
                continue
            code, out, err = run_cli(argv, server)
            assert code == 0 and VEHICLE not in out + err, (argv, out[:400], err[:400])
        described = json.loads(run_cli(['describe', url, '--json'], server)[1])['results'][0]
        assert {f['name'] for f in described['fields']} | set(described.get('withheld_fields', [])) == {f['name'] for f in metadata['fields']}
        # A named field can be asked for, filtered on and grouped by; the request carries it to the publisher.
        for name in names:
            sent = []
            server = planted_server(url, metadata, sent=sent)
            for argv in (['query', url, '--fields', name, '--json'], ['count', url, '--where', f"{name} LIKE 'A%'", '--json'],
                         ['count', url, '--where', f"UPPER({name}) = 'A'", '--json'], ['stats', url, '--group-by', name, '--json']):
                code, out, err = run_cli(argv, server)
                assert code == 0, (argv, out[:300], err[:300])
            assert any(name in p.get('outFields', '') for p in sent) and any(name in p.get('where', '') for p in sent)
            assert any(p.get('groupByFieldsForStatistics') == name for p in sent)
            named_layers += 1
        # Injection and other operations are still refused before any request.
        for where in ("OBJECTID IN (SELECT 1 FROM x)", "1=1 -- x", "1=1 /* x */", '"a" = 1', "a.b = 1", "1=1; x", "1=1 UNION ALL x", "Status='x"):
            assert run_cli(['count', url, '--where', where], no_network)[0] == 2, where
    assert named_layers >= 15, named_layers
    # One real example in full: a Canterbury consent holder's name comes back in every format.
    takes = ECAN + 'Resource_Consents_Active/MapServer/4'
    for fmt in ('json', 'geojson', 'csv'):
        out = json.loads(run_cli(['query', takes, '--fields', 'HolderName', '--format', fmt, '--json'], planted_server(takes, layer_metadata(takes)))[1])
        rows = [r.get('attributes', r.get('properties')) for r in out.get('results', out.get('features', []))] if fmt != 'csv' else None
        assert (PERSON in out['results'][0]['csv']) if fmt == 'csv' else rows[0]['HolderName'] == PERSON, out
    print(f'[PASS] named fields from {len(CONSENTS)} public consent, permit and register layers are returned ({named_layers} named fields)')


def check_vehicle_identifiers_withheld():
    metadata = layer_metadata(MVR)
    vehicle = field_policy.vehicle_id_fields(metadata['fields'])
    assert sorted(vehicle) == ['CHASSIS7', 'ENGINE_NUMBER', 'VIN11'], vehicle
    for name in vehicle + ['vin11', 'Engine_Number']:
        for argv in (['query', MVR, '--fields', name], ['query', MVR, '--fields', 'MAKE,' + name], ['count', MVR, '--where', f"{name} LIKE 'A%'"],
                     ['count', MVR, '--where', f"1=1 OR {name} IS NOT NULL"], ['stats', MVR, '--group-by', name], ['stats', MVR, '--sum', name],
                     ['stats', MVR, '--where', f"UPPER({name}) = 'A'"]):
            code, out, err = run_cli(argv, no_network)
            assert code == 2 and 'vehicle identifiers' in err, (argv, code, out, err)
    data = json.loads(run_cli(['query', MVR, '--json'], planted_server(MVR, metadata))[1])
    assert data['withheld_fields'] == ['chassis7', 'engine_number', 'vin11'] and VEHICLE not in json.dumps(data) and data['results'][0]['attributes']['MAKE'] == 'category'
    # Changing the case of a service name, or using another layer, does not open them.
    shouted = 'https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/mvr_mar26/FeatureServer/0'
    assert run_cli(['query', shouted, '--fields', 'ENGINE_NUMBER'], no_network)[0] == 2
    fields = [{'name': n, 'type': 'esriFieldTypeOID' if n == 'OBJECTID' else 'esriFieldTypeString'} for n in ('OBJECTID', 'Status', 'created_user', 'Editor', 'VIN', 'Engine_No')]
    other = dict(type='Feature Layer', name='Fleet', geometryType='esriGeometryPoint', objectIdField='OBJECTID', fields=fields, supportsStatistics=True)
    for fmt in ('json', 'geojson', 'csv'):
        code, out, _ = run_cli(['query', PLAIN, '--format', fmt, '--json'], planted_server(PLAIN, other))
        data = json.loads(out)
        assert code == 0 and VEHICLE not in out and 'created_user' in out and 'Editor' in out and data['withheld_fields'] == ['engine_no', 'vin'], out
    described = json.loads(run_cli(['describe', PLAIN, '--json'], planted_server(PLAIN, other))[1])['results'][0]
    assert [f['name'] for f in described['fields']] == ['OBJECTID', 'Status', 'created_user', 'Editor'] and described['withheld_fields'] == ['VIN', 'Engine_No']
    for word in ('province', 'vineyard', 'VINEYARD_AREA', 'engineering', 'Engine_Type'):
        assert not field_policy.is_vehicle_id(word), word
    print('[PASS] VIN, chassis and engine numbers stay out of every output, filter, group and sum')


def check_unreviewed_open():
    consent_like = [ECAN + 'Resource_Consents_Active/MapServer/20', QLDC.replace('Building_Consents', 'Some_Consent_Layer'),
                    PLAIN.replace('Flood_Plains', 'Resource_Consents'), PLAIN.replace('Flood_Plains', 'BuildingPermits')]
    ordinary = [QLDC.replace('Building_Consents', 'Some_Other_Layer'), PORIRUA_ZONES, TASMAN + 'OpenData_Regulatory/MapServer/1']
    for url in consent_like + ordinary:
        metadata = dict(type='Feature Layer', name='Layer', geometryType='esriGeometryPolygon', objectIdField='OBJECTID', supportsStatistics=True,
                        fields=[{'name': 'OBJECTID', 'type': 'esriFieldTypeOID'}, {'name': 'ConsentHolder', 'type': 'esriFieldTypeString'}])
        server = planted_server(url, metadata, regions=('17', '051'))
        for argv in (['query', url], ['count', url], ['describe', url], ['stats', url], ['at', url, '--lat', '-41.2', '--lon', '173.0']):
            code, out, err = run_cli([*argv, '--json'], server)
            data = json.loads(out)
            row = data['results'][0] if argv[0] == 'at' else data
            meta = row if argv[0] == 'at' else data['meta']
            assert code == 0 and meta['reviewed'] is False and meta['review_note'] == "not reviewed: check the layer's own terms and coverage", (argv, out[:400])
            assert (cli.REPEAT_NOTE in row.get('warnings', [])) == (url in consent_like), (argv, row.get('warnings'))
            assert ('robots_note' in meta) == ('tasman' in url), (argv, meta)
            if argv[0] in {'query', 'at'}:
                assert PERSON in out
        code, out, err = run_cli(['count', url], server)
        assert code == 0 and "Review: not reviewed: check the layer's own terms and coverage" in out, out
    # A consent layer is also recognised from its published name.
    metadata = dict(type='Feature Layer', name='Discharge Permits', geometryType='esriGeometryPolygon', objectIdField='OBJECTID', supportsStatistics=True,
                    fields=[{'name': 'OBJECTID', 'type': 'esriFieldTypeOID'}, {'name': 'Owner_Name', 'type': 'esriFieldTypeString'}])
    data = json.loads(run_cli(['count', PLAIN.replace('Flood_Plains', 'Assets'), '--json'], planted_server(PLAIN, metadata))[1])
    assert data['warnings'] == [cli.REPEAT_NOTE]
    # Reviewed layers carry their own notes, not the general one.
    for url in (NUTRIENT, ECAN + 'Resource_Consents_Active/MapServer/4'):
        meta = cli.provenance(url, 'ecan')
        assert meta['reviewed'] is True and 'review_note' not in meta and (meta.get('licence') or meta.get('licence_note'))
    assert cli.provenance(AKL_CONSENTS, 'akl')['reviewed'] and cli.row_warnings(AKL_CONSENTS) == [cli.REVIEWED_BY_URL[cli.layer_key(AKL_CONSENTS)]['repeated_rows']]
    print('[PASS] unreviewed layers open with the review note; unreviewed consent layers warn that rows repeat')


def check_exclusions():
    whk = cli.REGISTRY['whakatane']['roots'][0]
    refused = [whk + '/FreedomCamping_2023/FeatureServer/0', whk + '/ApprovedCamping/FeatureServer/0',
               TASMAN + 'OpenData_Environment_Hazards_LimitedAccess/MapServer/1', TASMAN + 'OpenData_Environment_LimitedAccess/MapServer/0',
               'https://gis.selwyn.govt.nz/arcgis/rest/services/Cemeteries/Plots/MapServer/0',
               'https://apps.dunedin.govt.nz/arcgis/rest/services/Public/Cemetery_Search/MapServer/0']
    for url in refused:
        for argv in (['query', url], ['count', url], ['describe', url], ['stats', url], ['at', url, '--lat', '-38', '--lon', '177']):
            code, out, err = run_cli([*argv, '--json'], no_network)
            assert code == 7 and json.loads(out)['error']['reason'] == 'excluded_source', (argv, code, out)
    assert run_cli(['count', whk + '/Dog_Control_Areas/FeatureServer/0'], lambda u, params=None, **k: {'type': 'Feature Layer', 'fields': []} if params is None else {'count': 3})[0] == 0
    # A burial register inside an ordinary service is caught from its metadata.
    for name, field in (('Cemetery Plots', 'PLOT'), ('Plots', 'DECEASED_SURNAME'), ('Records', 'IntermentDate')):
        metadata = dict(type='Feature Layer', name=name, geometryType='esriGeometryPoint', fields=[{'name': 'OBJECTID', 'type': 'esriFieldTypeOID'}, {'name': field, 'type': 'esriFieldTypeString'}])
        code, out, _ = run_cli(['count', PLAIN, '--json'], lambda u, params=None, **k: metadata if params is None else no_network())
        assert code == 7 and json.loads(out)['error']['reason'] == 'excluded_source', (name, field, out)
    # Discovery skips excluded folders and services, lists them, and does not call that truncation.
    def directory(url, params=None, kind='layer', **kwargs):
        if url == TASMAN.rstrip('/'):
            return {'services': [{'name': 'OpenData/OpenData_Regulatory', 'type': 'MapServer'}, {'name': 'OpenData/OpenData_Environment_LimitedAccess', 'type': 'MapServer'}]}
        return {'services': [], 'folders': ['OpenData', 'Cemeteries']}
    data = json.loads(run_cli(['services', 'tasman', '--json'], directory)[1])
    assert [r['name'] for r in data['results']] == ['OpenData/OpenData_Regulatory'] and not data['truncated'], data
    assert {e['source_url'].rsplit('/', 2)[-2 if e['source_url'].endswith('Server') else -1] for e in data['excluded']} == {'OpenData_Environment_LimitedAccess', 'Cemeteries'}, data['excluded']
    print('[PASS] staff-only, view-only and burial-record services are refused before any request')


def check_registry():
    for record in cli.REVIEWED:
        url = record['source_url']
        org, canonical = cli.validate_url(url, 'service' if record['kind'] == 'image' else 'layer')
        assert canonical == url and org == record['org'] and record['coverage']['area'] and record['publisher'] and record['topic'], url
        assert record.get('licence') or record.get('licence_note'), url
        # Review is metadata now: no field lists limit what a layer returns, and no caveat promises a name is withheld.
        assert 'fields' not in record, url
        assert 'withheld' not in record.get('caveat', '') or 'VIN' in record['caveat'], (url, record['caveat'])
    assert len(cli.REVIEWED_BY_URL) == len(cli.REVIEWED)
    assert not any('reviewed_only' in info for info in cli.REGISTRY.values())
    for code, host in (('tasman', 'gispublic.tasman.govt.nz'), ('porirua', 'maps.poriruacity.govt.nz')):
        info = cli.REGISTRY[code]
        assert any(host in r for r in info['roots']) and 'robots.txt' in info['robots_note'], code
        assert any(r['org'] == code and r.get('ok') for r in cli.VERIFICATION), code
    assert not any('rangitikei' in r.lower() or 'rH83DoI7Xdq2nG28' in r for i in cli.REGISTRY.values() for r in i['roots'])
    orgs = {r['org']: r for r in json.loads(run_cli(['orgs', '--json'], no_network)[1])['results']}
    assert 'robots.txt' in orgs['tasman']['robots_note'] and orgs['whakatane']['excluded_services'] and 'reviewed_layers_only' not in orgs['ecan']
    for name, preset in cli.PRESETS.items():
        assert preset['description'] and preset['note'] and preset['layers'], name
        for layer in preset['layers']:
            record = cli.REVIEWED_BY_URL[cli.layer_key(layer['url'])]
            assert layer['distance'] or record['geometry_type'] == 'esriGeometryPolygon', (name, layer)
    listed = cli.execute(cli.parser().parse_args(['layers', '--curated', 'reviewed', '--topic', 'water takes', '--json']))
    assert len(listed['results']) >= 5 and all(r['topic'] == 'water takes' for r in listed['results'])
    print(f'[PASS] {len(cli.REVIEWED)} reviewed layers have a topic, licence record and coverage; Tasman and Porirua carry their robots.txt note')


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
    # Regression: running out of time before the count was known read as "nothing here".
    def out_of_time(url, params=None, **kwargs):
        if (params or {}).get('returnIdsOnly'):
            raise cli.ClientError('command exceeded 55-second deadline', 6, 'resource_limit')
        return zone_server('13', found=True)(url, params, **kwargs)
    for argv in (['query', NUTRIENT, *at], ['at', NUTRIENT, *at], ['query', NUTRIENT, *at, '--format', 'geojson'], ['query', NUTRIENT, *at[:-1]], ['query', NUTRIENT, '--json']):
        code, out, err = run_cli(argv, out_of_time)
        assert code == 6 and '55-second deadline' in out + err and 'no_feature' not in out + err, (argv, code, out, err)
    # Features that did arrive are kept when only the count is missing.
    failure = None
    def no_count(url, params=None, **kwargs):
        if (params or {}).get('returnCountOnly'):
            raise failure
        reply = zone_server('13', found=True)(url, params, **kwargs)
        return dict(reply, fields=[f for f in reply['fields'] if f['name'] != 'OBJECTID']) if params is None and 'fields' in reply else reply
    slow, outage = cli.ClientError('command exceeded 55-second deadline', 6, 'resource_limit'), cli.ClientError('upstream timed out after 10s', 5, 'upstream_http_failure', retry_after='417')
    # Regression: a count refused as a bad request, or answered by a maintenance page, threw the features away.
    refused, page = cli.ClientError('ArcGIS error: Invalid query', 6, 'upstream_arcgis_failure'), cli.ClientError('source schema failure: missing non-negative count', 6, 'malformed_response')
    for command, failure in ((c, f) for c in ('query', 'at') for f in (slow, outage, refused, page)):
        code, out, err = run_cli([command, PLAIN, *at], no_count)
        data = json.loads(out)
        row = data['results'][0] if command == 'at' else data
        assert code == 0 and row['point_status'] == 'feature_found' and row['incomplete'] is True and 'matched_count' not in row, (command, out, err)
        assert str(failure) in ' '.join(row['truncation_reasons']) and ('417' in out) == (failure is outage), out
        for extra in ([], ['--format', 'csv']) if command == 'query' else ([],):
            code, out, err = run_cli([command, PLAIN, *at[:-1], *extra], no_count)
            assert code == 0 and f'INCOMPLETE: {failure}' in out + err and ('417' in out + err) == (failure is outage), (extra, out, err)
    # A preset names the wait a failed layer asked for.
    preset = next(k for k, v in cli.PRESETS.items() if len(v['layers']) > 1)
    dead_url = cli.PRESETS[preset]['layers'][0]['url']
    def one_dead(url, params=None, **kwargs):
        if url == dead_url:
            raise outage
        return zone_server('13', found=True)(url, params, **kwargs)
    code, out, err = run_cli(['at', preset, *at], one_dead)
    assert code == 0 and [r['error'].get('retry_after') for r in json.loads(out)['results'] if r.get('error')] == ['417'], (out, err)
    assert 'retry after: 417' in run_cli(['at', preset, *at[:-1]], one_dead)[1]
    def all_dead(url, params=None, **kwargs):
        raise outage
    code, out, err = run_cli(['at', preset, *at], all_dead)
    assert code == 5 and '417' in out + err, (code, out, err)
    # Regression: of several waits, the longest is given, whether each is a date or a number of seconds.
    soon, later = (format_datetime(datetime.now(timezone.utc) + timedelta(seconds=n), usegmt=True) for n in (30, 600))
    for waits, longest in (((soon, later), later), ((soon, '600'), '600'), (('30', later), later), (('nonsense', '30'), '30')):
        def limited(url, params=None, **kwargs):
            raise cli.ClientError('network error: HTTP 503', 5, 'upstream_http_failure', retry_after=waits[0] if url == dead_url else waits[1])
        code, out, err = run_cli(['at', preset, *at], limited)
        assert code == 5 and json.loads(out)['error']['retry_after'] == longest, (waits, out, err)
    # Regression: a coverage check that was told to wait lost the wait.
    with patch.object(cli, 'council_areas', side_effect=cli.ClientError('network error: HTTP 429', 4, 'upstream_http_failure', retry_after='600')), \
            patch.dict(cli.REVIEWED_BY_URL, {cli.layer_key(PLAIN): {'coverage': {'regions': ['Canterbury']}}}):
        try:
            cli.point_status(argparse.Namespace(lat=-43.7, lon=171.7, distance=None), None, PLAIN, {}, 0)
            raise AssertionError('a failed coverage check must be an error')
        except cli.ClientError as exc:
            assert exc.details.get('retry_after') == '600', exc.details
    # Regression: a reply cut off part-way escaped as a traceback and lost the features already read.
    cut = MagicMock()
    cut.__enter__.return_value.read1.side_effect = http.client.IncompleteRead(b'')
    with patch.object(cli.urllib.request.OpenerDirector, 'open', return_value=cut):
        try:
            cli.fetch(PLAIN)
            raise AssertionError('a cut-off reply was accepted')
        except cli.ClientError as exc:
            assert exc.code == 5 and 'IncompleteRead' in str(exc), exc
    # Without declared councils the layer's own rectangle decides.
    box = {'xmin': 1700000, 'ymin': 5880000, 'xmax': 1800000, 'ymax': 5980000, 'spatialReference': {'wkid': 2193}}
    for place, extent, expected in ((['-36.85', '174.76'], box, 'coverage_unknown'), (['-43.5', '172.6'], box, 'outside_coverage'),
                                    (['-43.5', '172.6'], {'xmin': 'NaN', 'ymin': 'NaN', 'xmax': 'NaN', 'ymax': 'NaN'}, 'coverage_unknown')):
        code, out, _ = run_cli(['count', PLAIN, '--lat', place[0], '--lon', place[1], '--json'], zone_server('02', extent=extent))
        data = json.loads(out)
        assert code == 0 and data['point_status'] == expected and data['coverage_basis'], data
    assert 'not checked' in data['coverage_basis']
    # Regression: with an extent in a grid this tool cannot convert, an empty reply was called 'nothing here' and complete.
    old_grid = zone_server('02', extent=dict(box, spatialReference={'wkid': 27200}))
    spot = ['--lat', '-43.5', '--lon', '172.6']
    data = json.loads(run_cli(['at', PLAIN, *spot, '--json'], old_grid)[1])
    assert data['complete'] is False and data['results'][0]['point_status'] == 'coverage_unknown', data
    for command in ('at', 'count', 'query'):
        out = run_cli([command, PLAIN, *spot], old_grid)[1]
        assert 'coverage_unknown' in out and 'INCOMPLETE: Nothing was returned here, but' in out, out
    # Regression: CSV printed only its headings, with nothing to say whether the layer covers the place.
    code, out, err = run_cli(['query', PLAIN, *spot, '--format', 'csv'], old_grid)
    assert code == 0 and len(out.splitlines()) == 1 and 'coverage_unknown' not in out, out
    assert 'At this point: coverage_unknown' in err and 'INCOMPLETE: Nothing was returned here, but' in err, err
    err = run_cli(['query', PLAIN, *spot, '--format', 'csv'], zone_server('02', extent=box))[2]
    assert 'At this point: outside_coverage' in err, err
    found = json.loads(run_cli(['at', PLAIN, *spot, '--json'], zone_server('02', found=True, extent=dict(box, spatialReference={'wkid': 27200})))[1])
    assert found['complete'] is True and found['results'][0]['point_status'] == 'feature_found', found
    # Regression: a layer's rectangle was taken as proof of coverage, so a known gap in a flood model read as 'nothing here'.
    within = ['--lat', '-36.85', '--lon', '174.76']
    err = run_cli(['query', PLAIN, *within, '--format', 'csv'], zone_server('02', extent=box))[2]
    assert 'At this point: coverage_unknown' in err and 'INCOMPLETE: Nothing was returned here, but' in err, err
    with patch.dict(cli.REVIEWED_BY_URL, {cli.layer_key(PLAIN): {'coverage': {'area': 'New Zealand'}}}):
        assert json.loads(run_cli(['count', PLAIN, *within, '--json'], zone_server('02', extent=box))[1])['point_status'] == 'no_feature_at_point'
    # MPI's marine layers use WGS 84 / Mercator 41. The pair is one corner of a live MPI fishing area, in both systems.
    x, y = cli.project(-37.600719029743836, 176.3617564992491, 3994)
    assert abs(x - 6424710.5187) < 0.01 and abs(y + 3398904.3022) < 0.01, (x, y)
    # A publisher's own "not modelled" area counts as outside.
    flood = next(r for r in cli.REVIEWED if r['coverage'].get('not_covered_url') and r['org'] == 'horizons')
    def masked(url, params=None, **kwargs):
        if params and params.get('returnCountOnly'):
            return {'count': int(url == flood['coverage']['not_covered_url'])}
        return zone_server('08')(url, params, **kwargs)
    data = json.loads(run_cli(['count', flood['source_url'], '--lat', '-39.4', '--lon', '175.6', '--json'], masked)[1])
    assert data['point_status'] == 'outside_coverage' and 'not mapped' in data['coverage_basis']
    # Regression: a circle that only touches an unmapped area was called wholly outside coverage.
    circle = ['--lat', '-39.4', '--lon', '175.6', '--distance', '1000']
    data = json.loads(run_cli(['at', flood['source_url'], *circle, '--json'], masked)[1])
    assert data['complete'] is False and data['results'][0]['point_status'] == 'coverage_unknown' and 'some or all of the circle' in data['results'][0]['note'], data
    # Regression: a map of part of a council's area was taken to cover all of it, so Aoraki had 'nothing here'.
    east = next(r['source_url'] for r in cli.REVIEWED if r['name'].startswith('Eastern Canterbury liquefaction'))
    aoraki = ['--lat', '-43.735', '--lon', '170.097']
    for extra, found, state in (([], False, 'coverage_unknown'), (['--distance', '1000'], False, 'coverage_unknown'), (['--distance', '1000'], True, 'feature_found')):
        data = json.loads(run_cli(['at', east, *aoraki, *extra, '--json'], zone_server('13', found=found))[1])
        assert data['complete'] is False and data['results'][0]['point_status'] == state and 'eastern Canterbury' in data['results'][0]['note'], data
    assert json.loads(run_cli(['at', east, *aoraki, '--json'], zone_server('13', found=True))[1])['complete'] is True
    assert json.loads(run_cli(['at', east, *aoraki, '--json'], zone_server('14'))[1])['results'][0]['point_status'] == 'outside_coverage'
    for r in cli.REVIEWED:  # a flood map shows only what was modelled, so it needs a gap layer or the flag
        if 'Modelled or known extents only' in (r.get('caveat') or '') or r['topic'] == 'liquefaction':
            assert r['coverage'].get('partial') or r['coverage'].get('not_covered_url'), r['name']
    # A circle over a council boundary: the other council's side is never searched, whether or not something is found.
    def border(found, *codes, error=None):
        inner = zone_server('13', found=found, area_error=error)
        def fetch(url, params=None, **kwargs):
            if url == cli.AREAS_URL and not error:
                return {'features': [{'attributes': {'REGC2025_V1_00': c, 'REGC2025_V1_00_NAME': f'Region {c}', 'TA2026_V1_00': '060', 'TA2026_V1_00_NAME': 'T'}} for c in codes]}
            return inner(url, params, **kwargs)
        return fetch
    wide = ['--lat', '-43.9', '--lon', '171.75', '--distance', '5000']
    for found, state in ((False, 'coverage_unknown'), (True, 'feature_found')):
        data = json.loads(run_cli(['at', NUTRIENT, *wide, '--json'], border(found, '13', '14'))[1])
        row = data['results'][0]
        assert data['complete'] is False and row['point_status'] == state and row['circle_fully_covered'] is False and 'does not cover Region 14' in row['note'], data
        for command in ('at', 'count', 'query'):
            assert 'INCOMPLETE: This layer does not map all of the search circle' in run_cli([command, NUTRIENT, *wide], border(found, '13', '14'))[1], command
        assert 'INCOMPLETE: This layer does not map all' in run_cli(['query', NUTRIENT, *wide, '--format', 'csv'], border(found, '13', '14'))[2]
        data = json.loads(run_cli(['at', NUTRIENT, *wide, '--json'], border(found, '13', '99'))[1])  # open sea is no council's
        assert data['complete'] is True and 'circle_fully_covered' not in data['results'][0], data
    data = json.loads(run_cli(['at', NUTRIENT, *wide, '--json'], border(True, error=cli.ClientError('down', 5, 'upstream_http_failure')))[1])
    assert data['complete'] is False and data['results'][0]['circle_fully_covered'] is None and data['results'][0]['features'], data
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
    def one_down(url, params=None, **kwargs):
        if url == down:
            raise cli.ClientError('timed out', 5, 'upstream_http_failure')
        if params is None:
            return {'type': 'Feature Layer', 'name': 'Z', 'geometryType': 'esriGeometryPolygon', 'fields': [{'name': n, 'type': 'esriFieldTypeOID' if n == 'OBJECTID' else 'esriFieldTypeString'} for n in ('OBJECTID', 'ZONE_NAME', 'ZONE_COLOUR')]}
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
    answer = json.loads(run_cli(['at', NUTRIENT, *point, '--limit', '5'], paged)[1])
    data = answer['results'][0]
    assert data['matched_count'] == 450 and data['feature_count'] == 5 and data['truncated'] and answer['complete'] is False
    assert 'INCOMPLETE' in run_cli(['at', NUTRIENT, *point[:-1], '--limit', '5'], paged)[1]
    ids = ids[:5]
    assert json.loads(run_cli(['at', NUTRIENT, *point, '--limit', '5'], paged)[1])['complete'] is True
    preset = json.loads(run_cli(['at', 'farm-rule-zones', *point, '--limit', '4'], paged)[1])
    assert any(r.get('truncated') for r in preset['results']) and preset['complete'] is False
    # A reviewed layer asks for every column, so a column the publisher adds comes back too.
    def grown(url, params=None, **kwargs):
        if params is None:
            return {'type': 'Feature Layer', 'geometryType': 'esriGeometryPolygon', 'fields': [{'name': 'OBJECTID', 'type': 'esriFieldTypeOID'}, {'name': 'ZONE_NAME', 'type': 'esriFieldTypeString'}, {'name': 'NewOwner', 'type': 'esriFieldTypeString'}]}
        if params.get('outFields'):
            assert params['outFields'] == '*'
            return {'features': [{'attributes': {'OBJECTID': 7, 'ZONE_NAME': 'A', 'NewOwner': PERSON}}]}
        return zone_server('13', found=True)(url, params, **kwargs)
    data = json.loads(run_cli(['query', NUTRIENT, *point], grown)[1])
    assert data['results'][0]['attributes'] == {'OBJECTID': 7, 'ZONE_NAME': 'A', 'NewOwner': PERSON} and 'warnings' not in data
    # Flooded NZ keeps its allowlist: a listed column that vanished is reported; if all vanish the layer fails.
    flooded = cli.REGISTRY['flooded']['roots'][0] + '/flooded_nz_gdb_v2_202603181308/FeatureServer/0'
    def shrunk(url, params=None, **kwargs):
        if params is None:
            return {'type': 'Feature Layer', 'geometryType': 'esriGeometryPoint', 'fields': [{'name': 'objectid', 'type': 'esriFieldTypeOID'}, {'name': 'obs_date', 'type': 'esriFieldTypeDate'}, {'name': 'email', 'type': 'esriFieldTypeString'}]}
        if params.get('returnIdsOnly'):
            return {'objectIdFieldName': 'objectid', 'objectIds': [7]}
        assert params['outFields'] == 'objectid,obs_date', params
        return {'features': [{'attributes': {'objectid': 7, 'obs_date': 1, 'email': 'planted@example.invalid'}}]}
    code, out, _ = run_cli(['query', flooded, '--json'], shrunk)
    data = json.loads(out)
    assert code == 0 and 'impact' in data['warnings'][0] and data['results'][0]['attributes'] == {'objectid': 7, 'obs_date': 1}, out
    renamed = lambda url, params=None, **k: {'type': 'Feature Layer', 'geometryType': 'esriGeometryPoint', 'fields': [{'name': 'Other', 'type': 'esriFieldTypeString'}]} if params is None else {'objectIds': [1]}
    assert run_cli(['query', flooded], renamed)[0] == 6
    print('[PASS] paging, truncation, added columns and vanished allowlisted columns are reported')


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
    # An unreviewed consent layer still sums, with the repeated-rows warning; a named field can be the group.
    other = QLDC.replace('Building_Consents', 'Other_Consents')
    named = [{'ROW_COUNT': 3, 'SUM_0': 4.0, 'DESCRIPTION': PERSON}]
    data = json.loads(run_cli(['stats', other, '--group-by', 'DESCRIPTION', '--sum', 'ESTIMATED_COST', '--json'], server(named))[1])
    assert data['warnings'][0] == cli.REPEAT_NOTE and data['results'][0]['group'] == {'DESCRIPTION': PERSON} and sent[-1]['groupByFieldsForStatistics'] == 'DESCRIPTION', data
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
    assert code == 0 and data['results'] == [{'value': -12.5, 'raster': {'variable_name': 'FD', 'Category': 1, 'Creator': PERSON}}] and data['point_status'] == 'value_found', data
    empty = {'value': 'NoData', 'properties': None, 'catalogItems': None}
    data = json.loads(run_cli([*here, '--where', "variable_name = 'X'"], server(empty))[1])
    assert data['results'] == [] and data['point_status'] == 'no_value_at_point' and 'No raster matched' in data['note']
    sydney = ['identify', IMAGE, '--lat', '-33.8', '--lon', '151.2', '--json']
    assert json.loads(run_cli(sydney, server(empty))[1])['point_status'] == 'outside_coverage'
    crooked = dict(reply, properties={'Values': ['1']})
    assert run_cli(here, server(crooked))[0] == 6 and run_cli(here, server({'value': 'purple'}))[0] == 6 and run_cli(here, server({}))[0] == 6
    assert run_cli([*here, '--where', "Creator = 'x'"], server(empty))[0] == 0
    assert run_cli([*here, '--where', "Creator = 'x' OR 1 IN (SELECT 1)"], no_network)[0] == 2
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
    for check in (check_public_names_returned, check_vehicle_identifiers_withheld, check_unreviewed_open, check_exclusions, check_registry, check_point_states,
                  check_geometry_maths, check_presets, check_paging, check_stats, check_images, check_places):
        check()
        cli.ACTIVE_BUDGET = None


if __name__ == '__main__':
    run()
