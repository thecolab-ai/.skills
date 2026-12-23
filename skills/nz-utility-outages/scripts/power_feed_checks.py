#!/usr/bin/env python3
"""Offline checks for the lines-company feeds. Source shapes are real; places and numbers are made up."""
import copy
import html
import io
import json
import re
from contextlib import redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch

import cli
import power_feeds as feeds

NOW = datetime(2026, 12, 22, 2, 0, tzinfo=timezone.utc)  # 3 pm in New Zealand


def arr(*items):
    return [list(items), {'s': 'arr'}]


def cap_payload(entries=1, event='Planned power outage', text='Estimated restoration 4:30pm Tue 22 December. ', onset='2026-12-22T00:00:00+13:00'):
    base = 'https://outages.waipanetworks.co.nz/cap/'
    listed = ''.join(f'<entry><id>{n}</id><link rel="alternate" type="application/cap+xml" href="{base}{n}.xml"/></entry>' for n in range(entries))
    alert = (f'<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2"><sent>2026-12-20T10:00:00+13:00</sent><status>Actual</status>'
             f'<msgType>Alert</msgType><info><event>{event}</event><onset>{onset}</onset><expires>2026-12-22T16:00:00+13:00</expires>'
             f'<description>Planned for 12:00am Tue 22 December. {text}Affecting Sample Road.</description><area><areaDesc>Sampleton</areaDesc>'
             '<polygon>-37.95,175.15 -37.97,175.17</polygon></area></info></alert>')
    return {'index': f'<feed xmlns="http://www.w3.org/2005/Atom"><updated>2026-12-22T01:00:00Z</updated>{listed}</feed>',
            'details': {f'{base}{n}.xml': alert for n in range(min(entries, feeds.CAP_DETAIL_LIMIT))}}


def northpower_page(unplanned_count=1):
    planned = {'caseNumber': '1', 'publicStatus': ['Scheduled', {'class': 'X', 's': 'enm'}], 'outageStartDate': '2026-12-23T09:00:00+13:00',
               'outageEndDate': '2026-12-23T15:00:00+13:00', 'customerCount': 93, 'localityDescription': 'Sample Road', 'updatedDate': None}
    fault = {'incidentRef': 'INCD-1', 'faultStartTime': '2026-12-22T10:55:00+13:00', 'publicCustomerCount': 2, 'title': 'Fault Road', 'publicCause': 'Unknown'}
    state = {'plannedElectricityOutages': [{'2026-12-23': arr([planned, {'s': 'arr'}])}, {'s': 'arr'}],
             'unplannedElectricityOutages': arr([fault, {'s': 'arr'}]), 'unplannedFibreOutages': arr(),
             'outageState': [{'unplannedElectricityOutagesMeta': [{'lastUpdated': '2026-12-22T14:55:00+13:00', 'countUnplanned': unplanned_count}, {'s': 'clctn'}],
                              'unplannedFibreOutagesMeta': [{'countUnplannedFibre': 0}, {'s': 'clctn'}]}, {'s': 'wrbl'}]}
    snapshot = json.dumps({'data': state, 'memo': {'name': 'home'}})
    return f'<div wire:snapshot="{html.escape(snapshot)}"></div>'


def firstlight_page(count=4, last_column='Alternative Date'):
    heads = ['Status', 'Ref', 'Date', 'Duration', 'Affected Area', 'Customers', 'Reason', 'Notice', last_column]
    data = [
        ('', 'planned', '', 'Thu, 1 Jan 1970', '12:00 AM - 12:00 AM', '', '0', '', 'Scheduled', '-'),
        ('Gisborne', 'planned', '1', 'Tue, 22 Dec 2026', '10:00 PM - 2:00 AM', 'Night Rd', '9', 'Poles', 'Scheduled', '-'),
        ('Gisborne', 'planned', '2', 'Mon, 21 Dec 2026', '9:00 AM - 4:00 PM', 'Moved Rd', '8', 'Poles', 'Moved to alternate date', 'Tue, 22 Dec 2026'),
        ('Wairoa', 'planned', '3', 'Tue, 22 Dec 2026', '9:00 AM - 4:00 PM', 'Off Rd', '7', 'Poles', 'Cancelled - not using alt date', '-'),
        ('Wairoa', 'unplanned', '4', 'Tue, 22 Dec 2026', '8:00 AM - 11:00 AM', 'Back Rd', '0', 'Fault', 'Power Restored', '-'),
    ]
    rows = ''.join(f'<tr class="outage-table-row" data-region="{r[0]}" data-status="{r[1]}" id="x"><td>{r[1]}</td>'
                   + ''.join(f'<td class="nowrap">{cell}</td>' for cell in r[2:]) + '</tr>' for r in data)
    return (f'<span class="region-count" id="a">{count}</span><span>Last updated: </span><span>22 December 2026 - 02:46 PM</span>'
            + ''.join(f'<th>{h}</th>' for h in heads) + rows)


PAYLOADS = {
    'waipa': cap_payload(),
    'alpine': cap_payload(0),
    'mainpower': {
        'current_outages': {'J1': {'JobId': 'J1', 'Type': 'Outage-Planned', 'Area': 'Live Rd', 'CustomersOff': 33, 'StartTime': '22/12/2026 08:34', 'EndTime': 'TBA',
                                   'steps': {'s': {'properties': {'Status': 'Verified', 'Lat': -43.4, 'Lon': 172.6}}}}},
        'planned_jobs': {
            'J1': {'JobId': 'J1', 'Status': 'Confirmed', 'Area': 'Live Rd', 'CustomersOff': 33, 'PlannedStartTime': '22/12/2026 08:30', 'PlannedEndTime': '22/12/2026 16:30'},
            'J2': {'JobId': 'J2', 'Status': 'Complete', 'Area': 'Done Rd', 'CustomersOff': 1, 'PlannedStartTime': '21/12/2026 13:00', 'PlannedEndTime': '21/12/2026 17:00', 'AlternateStartTime': 'None'},
        },
    },
    'eanetworks': {
        'current': {'outages': [{'incident_id': 'E1', 'outage_type': 'PLANNED_OUTAGE', 'status': 'IN PROGRESS', 'start_time': '2026-12-21T20:08:38',
                                 'estimated_end_time': '2026-12-22T03:00:00', 'total_affected_customers': 51, 'longitude': 171.3, 'latitude': -43.8}]},
        'planned': {'outages': [{'incident_id': 'E2', 'outage_type': 'PLANNED_OUTAGE', 'status': 'SCHEDULED', 'start_time': '2026-12-21T20:00:00',
                                 'estimated_end_time': '2026-12-22T03:00:00', 'total_affected_customers': 6, 'postponed': True,
                                 'alternate_start_date': '2027-01-11T20:30:00', 'alternate_end_date': '2027-01-12T01:30:00'}]},
    },
    'northpower': northpower_page(),
    'firstlight': firstlight_page(),
    'networkwaitaki': {'features': [
        {'attributes': {'OBJECTID': 1, 'Type_of_Outage': 'Planned Outage', 'Start_Time': 1798135200000, 'End_Time': 1798160400000, 'Outage_AreasAffected': 'Sample Road', 'ICP_List': 'SECRET-ICP'}, 'centroid': {'x': 170.4, 'y': -44.7}},
        {'attributes': {'OBJECTID': 2, 'Type_of_Outage': 'Planned Outage - Draft', 'Start_Time': 1798135200000, 'End_Time': 1798160400000}}]},
    'electra': {'outages': [
        {'id': 'N1', 'type': 'current', 'status': 'Investigating', 'startTime': '2026-12-21T01:00:00+13:00', 'estimatedRestoration': '2026-12-21T05:00:00+13:00',
         'customersAffected': '1-10', 'areasAffected': 'Ōtaki', 'streetsAffected': 'Sample Rd', 'centre': {'lat': -40.7, 'lng': 175.1}, 'updatedTime': ''}]},
    'networktasman': [
        {'OutageReference': 7, 'OutageType': 'Planned', 'OutageArea': 'Sample Road', 'StartTime': '2026-12-22T09:30:00', 'FinishTime': '2026-12-22T14:00:00',
         'AltStartTime': '2026-12-24T09:30:00', 'AltFinishTime': '2026-12-24T14:00:00', 'PlannedAltEnabled': True, 'CustomersAffected': 14, 'Restored': False}],
}


def parsed(utility, payload=None):
    return feeds.parse(utility, copy.deepcopy(PAYLOADS[utility] if payload is None else payload), cli.source_meta(utility), NOW)


def rejects(utility, payload):
    try:
        parsed(utility, payload)
    except (ValueError, TypeError, KeyError, AttributeError):
        return
    raise AssertionError(f'{utility} accepted a changed source as a success')


def invoke(arguments, broken=()):
    def fake_fetch(utility, **_kwargs):
        if utility in broken:
            raise cli.SourceError(4, f'network error: {utility} blocked this request')
        if utility == 'wellington':
            return {'plannedOutages': [], 'unplannedOutages': []}
        return copy.deepcopy(PAYLOADS[utility])
    output = io.StringIO()
    with patch.object(cli, 'fetch', fake_fetch), redirect_stdout(output):
        code = cli.main(arguments)
    return code, output.getvalue()


def run():
    states = {name: [(row['id'], row['status']) for row in parsed(name)] for name in feeds.FEEDS}
    assert states['waipa'] == [('0', 'unknown')] and states['alpine'] == []
    assert states['mainpower'] == [('J1', 'current'), ('J2', 'resolved')], 'a live job must not be listed twice'
    assert states['eanetworks'] == [('E1', 'current'), ('E2', 'planned')], 'a postponed job uses its alternate date'
    assert states['northpower'] == [('1', 'planned'), ('INCD-1', 'current')]
    assert states['firstlight'] == [('1', 'planned'), ('2', 'current'), ('3', 'cancelled'), ('4', 'resolved')], states['firstlight']
    assert states['networkwaitaki'] == [('1', 'planned')], 'drafts are not notices'
    assert states['electra'] == [('N1', 'current')] and states['networktasman'] == [('7', 'planned')]
    print('[PASS] fixture nine lines-company feeds normalise status, moves, cancellations and restorations')

    assert parsed('mainpower')[0]['start'] == '2026-12-21T19:34:00Z' and parsed('mainpower')[0]['end'] is None
    assert parsed('eanetworks')[0]['start'] == '2026-12-21T20:08:38Z', 'EA Networks times are already UTC'
    night = parsed('firstlight')[0]
    assert (night['start'], night['end']) == ('2026-12-22T09:00:00Z', '2026-12-22T13:00:00Z'), 'runs past midnight'
    electra = parsed('electra')[0]
    assert electra['affected_count'] is None and electra['affected_text'] == '1-10' and electra['expected_end_passed'] is True
    assert parsed('waipa')[0]['geometry']['coordinates'] == [175.16, -37.96]
    # Regression: Waipā moves an alert's expiry to an hour after each request, so finished work stayed current.
    def waipa(text, **options):
        row = parsed('waipa', cap_payload(text=text, **options))[0]
        assert row['alert_expires'] == '2026-12-22T03:00:00Z', row
        return row['status'], row['end'], 'status_note' in row, 'start_note' in row
    assert waipa('Estimated restoration 4:30pm Tue 22 December. ') == ('unknown', '2026-12-22T03:30:00Z', True, True)
    assert waipa('Estimated restoration 4:30pm Tue 22 December. ', onset='2026-12-22T09:00:00+13:00') == ('current', '2026-12-22T03:30:00Z', False, False)
    assert waipa('Estimated restoration 2:30pm Tue 22 December. ') == ('unknown', '2026-12-22T01:30:00Z', True, True)
    for unclear in ('', 'Estimated restoration unknown. ', 'Estimated restoration 4:30pm Mon 22 December. ', 'Estimated restoration 4:30pm Thu 31 June. '):
        assert waipa(unclear) == ('unknown', None, True, True), unclear
    assert waipa('Estimated restoration 1:00am Fri 1 January. ', onset='2026-12-31T21:00:00+13:00') == ('planned', '2026-12-31T12:00:00Z', False, False)
    assert waipa('Estimated restoration 2pm Tue 22 December. ', event='Unplanned power outage')[0] == 'current', 'a listed fault stays current'
    # Regression: a cancellation, which need not repeat the details, stopped every other notice being read.
    def alerts(kind, refers, *, sent='2026-12-22T10:00:00+13:00', info=''):
        feed = cap_payload(3)
        links = list(feed['details'])
        for n, link in enumerate(links):
            feed['details'][link] = feed['details'][link].replace('<sent>', f'<identifier>job-{n}</identifier><sender>op</sender><sent>')
        feed['details'][links[2]] = (f'<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2"><identifier>msg</identifier><sender>op</sender><sent>{sent}</sent>'
                                     f'<status>Actual</status><msgType>{kind}</msgType><references>{refers}</references>{info}</alert>')
        rows = parsed('waipa', feed)
        told[:] = [row['description'] for row in rows if row['source_status'] == 'Cancel']
        named[:] = [row.get('cancels') for row in rows if row['id'] == '2']
        words[:] = [row['description'] or '' for row in rows if row['id'] == '2']
        first_words[:] = [row['description'] or '' for row in rows if row['id'] == '0']
        noted[:] = [row['id'] for row in rows if 'another issue' in row.get('status_note', '')]
        return {row['id']: row['status'] for row in rows}
    told, named, noted, words, first_words = [], [], [], [], []
    job = 'op,job-0,2026-12-20T10:00:00+13:00'
    assert alerts('Cancel', job) == {'0': 'cancelled', '1': 'unknown'}
    assert alerts('Cancel', 'op,gone,2026-12-01T10:00:00+13:00') == {'0': 'unknown', '1': 'unknown', '2': 'cancelled'}
    assert alerts('Cancel', job, sent='2026-12-19T10:00:00+13:00') == {'0': 'unknown', '1': 'unknown', '2': 'cancelled'}, 'the notice was sent again later'
    # Regression: one matching reference hid the other notices that a cancellation names.
    for refers in (f'{job} op,gone,2026-12-01T10:00:00+13:00', f'op,gone,2026-12-01T10:00:00+13:00 {job}'):
        assert alerts('Cancel', refers) == {'0': 'cancelled', '1': 'unknown', '2': 'cancelled'}
        assert told == ['Cancels notice gone (the issue sent 2026-12-01T10:00:00+13:00). The feed gives no other details.'], told
    # Regression: a notice sent again under the same name was hidden by a cancellation of its earlier issue.
    first = 'op,job-0,2026-12-20T09:00:00+13:00'
    assert alerts('Cancel', f'{first} op,job-1,2026-12-20T10:00:00+13:00') == {'0': 'unknown', '1': 'cancelled', '2': 'cancelled'}
    assert (named, noted) == ([['job-0 (the issue sent 2026-12-20T09:00:00+13:00)']], ['0']), (named, noted)
    # Regression: a reference to a later issue, listed or not, was taken to name the earlier one too.
    later = 'op,job-0,2026-12-20T11:00:00+13:00'
    assert alerts('Cancel', later) == {'0': 'unknown', '1': 'unknown', '2': 'cancelled'}
    assert (named, noted) == ([['job-0 (the issue sent 2026-12-20T11:00:00+13:00)']], ['0']), (named, noted)
    block = next(iter(cap_payload()['details'].values()))
    block = block[block.index('<info>'):block.index('</alert>')]
    assert alerts('Update', later, info=block) == {'0': 'unknown', '1': 'unknown', '2': 'unknown'}
    assert alerts('Cancel', 'op,job-0') == {'0': 'cancelled', '1': 'unknown'}, 'a reference with no time names what was sent before it'
    # Regression: a cancellation with details of its own did not say which notices it cancels.
    whole = next(iter(cap_payload()['details'].values()))
    whole = whole[whole.index('<info>'):whole.index('</alert>')]
    assert alerts('Cancel', 'op,gone,2026-12-01T10:00:00+13:00 op,lost,2026-12-01T10:00:00+13:00', info=whole)['2'] == 'cancelled'
    assert named == [[f'{name} (the issue sent 2026-12-01T10:00:00+13:00)' for name in ('gone', 'lost')]], named
    # Regression: the description of a cancellation with details did not say which notices it cancels, or left out its details.
    for refers, about in (('op,gone,2026-12-01T10:00:00+13:00 op,lost,2026-12-01T10:00:00+13:00', ', '.join(named[0])), (f'{job} op,gone,2026-12-01T10:00:00+13:00', named[0][0])):
        assert alerts('Cancel', refers, info=whole)['2'] == 'cancelled'
        assert any(text.startswith('Planned') and text.endswith(f'Cancels notice {about}.') for text in words), words
    assert alerts('Cancel', f'{job} op,job-1,2026-12-20T10:00:00+13:00') == {'0': 'cancelled', '1': 'cancelled'}
    # Regression: the operator's reason was lost when every notice a cancellation names was still listed.
    assert alerts('Cancel', job) == {'0': 'cancelled', '1': 'unknown'} and first_words[0].startswith('Planned'), first_words
    reason = 'Work cancelled; no interruption today.'
    for given in (f'<info><description>{reason}</description></info>', f'<note>{reason}</note>',
                  f'<info><description>\n  </description></info><note>{reason}</note>'):
        assert alerts('Cancel', job, info=given) == {'0': 'cancelled', '1': 'unknown'}
        assert first_words[0].startswith(f'The operator cancelled this notice: "{reason}" The original notice said: Planned'), first_words
    assert alerts('Cancel', 'op,gone,2026-12-01T10:00:00+13:00', info=f'<note>{reason}</note>')['2'] == 'cancelled'
    assert told == [f'{reason} Cancels notice gone (the issue sent 2026-12-01T10:00:00+13:00).'], told
    # Regression: a description of only spaces hid the reason in the note.
    blank = re.sub(r'<description>.*?</description>', '<description>\n  </description>', whole, flags=re.S) + f'<note>{reason}</note>'
    assert '<description>\n  </description>' in blank
    assert alerts('Cancel', 'op,gone,2026-12-01T10:00:00+13:00', info=blank)['2'] == 'cancelled'
    assert any(text == f'{reason} Cancels notice gone (the issue sent 2026-12-01T10:00:00+13:00).' for text in words), words
    assert alerts('Ack', job) == {'0': 'unknown', '1': 'unknown'}
    block = next(iter(cap_payload()['details'].values()))
    assert alerts('Update', job, info=block[block.index('<info>'):block.index('</alert>')]) == {'1': 'unknown', '2': 'unknown'}, 'an update replaces the old notice'
    # Regression: only the first of several published places could match a search nearby.
    wide = copy.deepcopy(PAYLOADS)
    plan = lambda lat, lon: {'properties': {'Lat': lat, 'Lon': lon}}
    wide['mainpower']['planned_jobs']['J3'] = {**wide['mainpower']['planned_jobs']['J2'], 'JobId': 'J3', 'Status': 'Confirmed',
                                               'plans': {'a': plan(-42.878, 173.298), 'b': plan(-42.835, 173.286), 'c': plan(-42.835, 173.286), 'd': plan(None, None)}}
    wide['mainpower']['current_outages']['J1']['steps'].update(t={'properties': {'Status': 'Restored', 'Lat': -44, 'Lon': 172}}, u={'properties': {'Status': 'Verified', 'Lat': -43.5, 'Lon': 172.7}})
    second = '<area><areaDesc>Farton</areaDesc><polygon>-38.95,176.15 -38.97,176.17</polygon></area></info>'
    wide['waipa']['details'] = {key: text.replace('</info>', second) for key, text in wide['waipa']['details'].items()}
    assert [row['geometry'] for row in parsed('mainpower', wide['mainpower'])] == [
        {'type': 'MultiPoint', 'coordinates': [[172.6, -43.4], [172.7, -43.5]]}, None, {'type': 'MultiPoint', 'coordinates': [[173.298, -42.878], [173.286, -42.835]]}]
    assert parsed('waipa', wide['waipa'])[0]['geometry']['coordinates'] == [[175.16, -37.96], [176.16, -38.96]]
    with patch.dict(PAYLOADS, wide):
        for query, found in ((['near', '--near', '173.286,-42.835', '--radius', '1'], ['J3']), (['near', '--near', '176.16,-38.96', '--radius', '1'], ['0']),
                             (['outages', '--bbox', '173.28,-42.84,173.29,-42.83'], ['J3']), (['near', '--near', '172,-44', '--radius', '1'], [])):
            code, text = invoke([*query, '--utility', 'power', '--json'])
            data = json.loads(text)
            assert code == 0 and [row['id'] for row in data['results']] == found and all(row.get('distance_km', 0) == 0 for row in data['results']), text
        code, text = invoke(['near', '--near', '173.286,-42.835', '--radius', '1', '--utility', 'power', '--format', 'geojson'])
        assert json.loads(text)['features'][0]['geometry']['type'] == 'MultiPoint', text
    # Regression: planned work counted as current by the clock alone, though the operator's own list of current outages lacked it.
    late = copy.deepcopy(PAYLOADS)
    late['mainpower']['planned_jobs']['J3'] = {**late['mainpower']['planned_jobs']['J1'], 'JobId': 'J3'}
    late['mainpower']['planned_jobs']['J4'] = {**late['mainpower']['planned_jobs']['J1'], 'JobId': 'J4', 'Status': 'In Progress'}
    late['eanetworks']['planned']['outages'].append({**late['eanetworks']['planned']['outages'][0], 'incident_id': 'E3', 'postponed': False})
    assert {row['id']: row['status'] for row in parsed('mainpower', late['mainpower'])} == {'J1': 'current', 'J2': 'resolved', 'J3': 'unknown', 'J4': 'current'}
    assert {row['id']: (row['status'], 'status_note' in row) for row in parsed('eanetworks', late['eanetworks'])} == {'E1': ('current', False), 'E2': ('planned', False), 'E3': ('unknown', True)}

    # Regression: work the operator says is in progress left the current list once its estimated end passed.
    over = copy.deepcopy(PAYLOADS)
    base = over['mainpower']['planned_jobs']['J1']
    over['mainpower']['planned_jobs'] = {'J5': {**base, 'JobId': 'J5', 'Status': 'In Progress', 'PlannedEndTime': '22/12/2026 12:00'},
                                         'J6': {**base, 'JobId': 'J6', 'PlannedEndTime': '22/12/2026 12:00'}}
    job = over['eanetworks']['planned']['outages'][0]
    past = {'alternate_start_date': '2026-12-21T20:30:00', 'alternate_end_date': '2026-12-22T01:30:00'}
    over['eanetworks']['planned']['outages'] = [{**job, 'incident_id': 'E4', 'status': 'IN PROGRESS', 'postponed': False, 'estimated_end_time': '2026-12-22T01:00:00'}, job]
    over['eanetworks']['current']['outages'] += [{**job, 'incident_id': 'E5', 'status': 'IN PROGRESS', **past}, {**job, 'incident_id': 'E6'}]
    shown = {row['id']: (row['status'], row.get('expected_end_passed', False)) for name in ('mainpower', 'eanetworks') for row in parsed(name, over[name])}
    assert shown == {'J1': ('current', False), 'J5': ('current', True), 'J6': ('unknown', False), 'E1': ('current', False), 'E2': ('planned', False),
                     'E4': ('current', True), 'E5': ('current', True), 'E6': ('planned', False)}, shown

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW
    with patch.dict(PAYLOADS, late), patch.object(cli, 'datetime', Clock):
        for utility, listed, omitted in (('mainpower', ['J1', 'J4'], 1), ('eanetworks', ['E1'], 1)):
            code, text = invoke(['outages', '--utility', utility, '--status', 'current', '--json'])
            data = json.loads(text)
            assert code == 0 and [row['id'] for row in data['results']] == listed, text
            assert (data['meta']['unknown_status_excluded'], data['meta']['expected_end_passed_excluded']) == (omitted, 0), text
            assert {row['current_basis'] for row in data['results']} == {'operator'}, text
        # Waipā has no such list. A start given as midnight is only a date, so that work is not called current.
        data = json.loads(invoke(['outages', '--utility', 'waipa', '--status', 'current', '--json'])[1])
        assert (data['results'], data['meta']['unknown_status_excluded'], data['meta']['expected_end_passed_excluded']) == ([], 1, 0), data
        assert 'does not show if work has begun' in invoke(['outages', '--utility', 'waipa'])[1]
    timed = {'waipa': cap_payload(onset='2026-12-22T09:00:00+13:00')}
    with patch.dict(PAYLOADS, timed), patch.object(cli, 'datetime', Clock):
        # With a real start time it stays current, marked as resting on the published time.
        data = json.loads(invoke(['outages', '--utility', 'waipa', '--status', 'current', '--json'])[1])
        assert [row['current_basis'] for row in data['results']] == ['published_time'], data
        assert 'has not said it started' in invoke(['outages', '--utility', 'waipa'])[1]
    with patch.dict(PAYLOADS, late), patch.object(cli, 'datetime', Clock):
        assert 'does not list it as under way' in invoke(['outages', '--utility', 'mainpower'])[1]
    print('[PASS] fixture planned work is current only when listed, or says it rests on the published time')
    everything = json.dumps([parsed(name) for name in feeds.FEEDS])
    assert 'SECRET-ICP' not in everything, 'customer connection numbers must never be returned'
    print('[PASS] fixture times, ranges, points and withheld connection numbers')

    many = cap_payload(feeds.CAP_DETAIL_LIMIT + 3)
    meta = cli.source_meta('waipa')
    assert len(feeds.parse('waipa', many, meta, NOW)) == feeds.CAP_DETAIL_LIMIT and 'only the first' in meta['partial_note']
    rejects('waipa', {'index': '<html/>', 'details': {}})
    rejects('northpower', '<html>new site</html>')
    rejects('northpower', northpower_page(unplanned_count=5))
    rejects('firstlight', firstlight_page(count=9))
    rejects('firstlight', firstlight_page(last_column='Other'))
    rejects('networkwaitaki', {'error': {'code': 400}})
    rejects('networkwaitaki', {**PAYLOADS['networkwaitaki'], 'exceededTransferLimit': True})
    rejects('electra', {'items': []})
    rejects('eanetworks', {'current': {}, 'planned': {}})
    rejects('mainpower', {'planned_jobs': {}})
    rejects('networktasman', [{'OutageReference': 1}])
    print('[PASS] fixture changed, short or partial feeds are errors, never an empty list')

    code, text = invoke(['outages', '--utility', 'alpine'])
    assert code == 0 and 'Alpine Energy' in text and 'not proof that supply is on' in text, text
    code, text = invoke(['outages', '--utility', 'power', '--area', 'otaki', '--json'], broken=('mainpower',))
    data = json.loads(text)
    assert code == 0 and [row['id'] for row in data['results']] == ['N1'], text
    assert data['meta']['complete'] is False and 'MainPower' in data['meta']['networks_failed'] and 'MainPower' not in data['meta']['networks_checked']
    assert any('Vector' in names for names in data['meta']['networks_not_covered'].values())
    code, text = invoke(['outages', '--utility', 'power', '--area', 'nowhere', '--json'])
    data = json.loads(text)
    assert code == 0 and data['results'] == [] and 'Electra' in data['meta']['empty_note'] and data['meta']['complete'] is True
    code, text = invoke(['outages', '--utility', 'power', '--json'], broken=cli.POWER)
    assert code == 4 and json.loads(text)['results'] == [], text
    code, text = invoke(['outages', '--utility', 'power', '--status', 'current', '--json'])
    assert code == 0 and all(row['status'] == 'current' for row in json.loads(text)['results'])
    code, text = invoke(['outages', '--utility', 'firstlight', '--bbox', '174,-40,179,-37', '--json'])
    assert code == 7, text
    output = io.StringIO()
    gone = cli.nzfetch.FetchError('HTTP 404 from https://www.kiwirail.co.nz/x.pdf')
    with patch.object(cli.nzfetch, 'fetch_bytes', side_effect=gone), redirect_stdout(output):
        code = cli.main(['rail-closures', '--json'])
    assert code == 7 and 'at.govt.nz' in json.loads(output.getvalue())['error']['message'], output.getvalue()
    print('[PASS] CLI says the rail calendar was withdrawn and where to look')
    print('[PASS] CLI power answers name networks checked, failed and not covered')


if __name__ == '__main__':
    run()
