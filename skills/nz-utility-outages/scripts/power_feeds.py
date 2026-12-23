#!/usr/bin/env python3
"""Keyless lines-company outage feeds: fetch and normalise to the skill's record shape."""
from __future__ import annotations

import html
import json
import math
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import json_reply
import nzfetch
from nztime import NZ

NO_LICENCE = 'No open licence stated; link to the operator and do not republish the data'
ATOM, CAP = '{http://www.w3.org/2005/Atom}', '{urn:oasis:names:tc:emergency:cap:1.2}'
CAP_DETAIL_LIMIT = 25
WAITAKI = ('https://services8.arcgis.com/Xtzo44ZyGkbH7Z7m/arcgis/rest/services/'
           'Outage_Area_Creator_Public_View/FeatureServer/0/query')


def feed(publisher, source_url, page_url, coverage, note, spatial=True, licence=NO_LICENCE):
    return {'publisher': publisher, 'source_url': source_url, 'page_url': page_url, 'access': 'supported',
            'coverage': coverage, 'spatial': spatial, 'licence': licence, 'note': note}


FEEDS = {
    'waipa': feed('Waipā Networks', 'https://outages.waipanetworks.co.nz/cap/feed.xml',
                  'https://outages.waipanetworks.co.nz/', 'Waipā: Te Awamutu, Cambridge, Kawhia',
                  'Public CAP alert feed with outage areas; no customer counts.'),
    'alpine': feed('Alpine Energy', 'https://outages.alpineenergy.co.nz/cap/feed.xml',
                   'https://outages.alpineenergy.co.nz/', 'South Canterbury: Timaru, Temuka, Geraldine, Waimate',
                   'Public CAP alert feed with outage areas; no customer counts.'),
    'mainpower': feed('MainPower', 'https://outages.mainpower.co.nz/jobs?source=pcc&view=external',
                      'https://outages.mainpower.co.nz/', 'North Canterbury: Rangiora, Kaiapoi, Kaikōura',
                      'Public JSON of current outages and planned jobs.'),
    'eanetworks': feed('EA Networks', 'https://outages-eanetworks-co-nz.vercel.app/api/get-outages',
                       'https://outages-eanetworks-co-nz.vercel.app/', 'Ashburton district',
                       'Public JSON, one request for current and one for planned outages. The feed gives no usable total.'),
    'northpower': feed('Northpower', 'https://outages.northpower.nz/', 'https://outages.northpower.nz/',
                       'Whangārei and Kaipara, power and fibre',
                       'Data embedded in the public outage page. Planned work is what that page lists by default, not all future work.',
                       licence='Non-commercial, informational use with acknowledgement: https://northpower.com/terms-of-use'),
    'firstlight': feed('Firstlight Network', 'https://firstlightnetwork.co.nz/tell-me-about/outages',
                       'https://firstlightnetwork.co.nz/tell-me-about/outages', 'Gisborne, East Coast and Wairoa',
                       'Table on the public outage page; no locations on a map.', spatial=False),
    'networkwaitaki': feed('Network Waitaki', WAITAKI, 'https://www.networkwaitaki.co.nz/', 'North Otago: Oamaru, Kurow',
                           'Public map layer, almost only planned work. Faults are not reliably listed: phone the company.'),
    'electra': feed('Electra', 'https://electra.co.nz/wp-json/public/v1/outages', 'https://electra.co.nz/',
                    'Kāpiti and Horowhenua: Paraparaumu, Ōtaki, Levin',
                    'Public JSON. Refuses some overseas networks. Small customer counts come as a range.'),
    'networktasman': feed('Network Tasman', 'https://networktasman.co.nz/outages.json', 'https://networktasman.co.nz/',
                          'Nelson and Tasman: Richmond, Motueka, Golden Bay',
                          'Public JSON. Refuses some overseas networks. Nelson Electricity says it has merged into this company.',
                          spatial=False),
}
# Named in every whole-country answer, so an empty result is never read as "the power is on".
NOT_COVERED = {
    'in the nz-electricity skill': ['Vector', 'Orion', 'Powerco', 'Aurora Energy', 'WEL Networks', 'Unison', 'Counties Energy', 'Top Energy'],
    'terms need written consent': ['The Power Company', 'OtagoNet', 'Electricity Invercargill'],
    'site refuses automated access': ['Horizon Networks', 'Westpower', 'The Lines Company'],
    'no readable feed found': ['Marlborough Lines', 'Scanpower', 'Centralines', 'Buller Electricity'],
}
HOSTS = {urllib.parse.urlparse(item['source_url']).hostname for item in FEEDS.values()}


def get(url, *, as_json=False):
    if as_json:
        return json_reply.fetch_json(url, timeout=10, accept='*/*', allowed_hosts=HOSTS)
    return nzfetch.fetch_bytes(url, timeout=10, expect_json=False, allowed_hosts=HOSTS)[0].decode('utf-8-sig')


def fetch(utility):
    url = FEEDS[utility]['source_url']
    if utility in ('waipa', 'alpine'):
        index = get(url)
        details = {}
        for link in cap_links(index)[:CAP_DETAIL_LIMIT]:
            details[link] = get(link)
        return {'index': index, 'details': details}
    if utility == 'eanetworks':
        return {tab: get(f'{url}?tab={tab}', as_json=True) for tab in ('current', 'planned')}
    if utility == 'networkwaitaki':
        query = {
            'where': "Type_of_Outage IN ('Planned Outage','Unplanned Outage') AND "
                     "(End_Time IS NULL OR End_Time >= CURRENT_TIMESTAMP - INTERVAL '1' DAY)",
            'outFields': 'OBJECTID,Type_of_Outage,Outage_Description,Start_Time,End_Time,Outage_AreasAffected',
            'returnGeometry': 'false', 'returnCentroid': 'true', 'outSR': '4326', 'orderByFields': 'Start_Time', 'f': 'json',
        }
        return get(f'{url}?{urllib.parse.urlencode(query)}', as_json=True)
    return get(url, as_json=utility in ('electra', 'networktasman', 'mainpower'))


# --- shared helpers ----------------------------------------------------------

def need(row, *fields):
    if not isinstance(row, dict):
        raise ValueError('source record is not an object')
    missing = [name for name in fields if name not in row]
    if missing:
        raise ValueError('source record is missing required fields: ' + ', '.join(missing))
    return row


def rows_of(value):
    if not isinstance(value, list) or len(value) > 5000:
        raise ValueError('source must return a bounded list')
    return value


def words(value):
    text = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', str(value or '')))).strip(' ,')
    return text or None


def when(value, zone=NZ, form=None):
    """Any published time as UTC text; blank, 'None' and 'TBA' become None."""
    if value is None or str(value).strip() in ('', 'None', 'TBA'):
        return None
    text = str(value).strip()
    parsed = datetime.strptime(text, form) if form else datetime.fromisoformat(text.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=zone)
    return parsed.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def spot(lon, lat):
    if lon is None or lat is None:
        return None
    lon, lat = float(lon), float(lat)
    if not (math.isfinite(lon) and math.isfinite(lat) and 160 <= lon <= 180 and -50 <= lat <= -30):
        raise ValueError('source coordinates are outside New Zealand')
    return {'type': 'Point', 'coordinates': [round(lon, 6), round(lat, 6)]}


def spots(pairs):
    """Every place an operator gives for one notice: a Point, a MultiPoint, or None."""
    found = list(dict.fromkeys(tuple(place['coordinates']) for lon, lat in pairs if (place := spot(lon, lat))))
    if len(found) < 2:
        return {'type': 'Point', 'coordinates': list(found[0])} if found else None
    return {'type': 'MultiPoint', 'coordinates': [list(pair) for pair in found]}


def people(value):
    """(count, published text). A range such as '1-10' is kept as text, never turned into a number."""
    if value is None or str(value).strip() == '':
        return None, None
    text = str(value).strip()
    if re.fullmatch(r'\d+', text):
        return int(text), None
    return None, text


def window(start, end, now):
    begin = datetime.fromisoformat(start.replace('Z', '+00:00')) if start else None
    finish = datetime.fromisoformat(end.replace('Z', '+00:00')) if end else None
    if begin and begin > now:
        return 'planned'
    if begin and finish and finish >= now:
        return 'current'
    return 'unknown'  # The planned time has passed; that does not prove power is back.


def unlisted(status):
    """For an operator that also lists what is off now: a published time alone does not show the work has started."""
    if status != 'current':
        return {'status': status}
    return {'status': 'unknown', 'status_note': 'Its published time has started, but the operator does not list it as under way. It may be late or not posted yet.'}


def make(utility, meta, identifier, status, *, kind='power_outage', start=None, end=None, area=None, geometry=None,
         customers=None, description=None, planned=False, source_status=None, updated=None, **extras):
    if identifier is None or str(identifier).strip() == '':
        raise ValueError('source record has no identifier')
    affected, affected_text = people(customers)
    item = {
        'utility': utility, 'id': str(identifier), 'kind': kind, 'status': status, 'start': start, 'end': end,
        'area': words(area), 'geometry': geometry, 'affected_count': affected, 'description': words(description),
        'planned_work': planned, 'source_status': source_status, 'end_is_estimate': True, **extras, **meta,
    }
    if affected_text:
        item['affected_text'] = affected_text
    if updated:
        item['latest_data'] = updated
    return item


# --- one parser per feed -----------------------------------------------------

def cap_links(index):
    try:
        root = ET.fromstring(index)
    except ET.ParseError as exc:
        raise ValueError(f'CAP feed is not XML: {exc}') from exc
    if root.tag != f'{ATOM}feed' or root.find(f'{ATOM}updated') is None:
        raise ValueError('CAP feed layout changed')
    links = []
    for entry in root.iter(f'{ATOM}entry'):
        link = entry.find(f"{ATOM}link[@type='application/cap+xml']")
        if link is None or not link.get('href'):
            raise ValueError('CAP entry has no alert link')
        links.append(link.get('href'))
    return links


RESTORED_BY = re.compile(r'Estimated restoration\s+(\d{1,2})(?::(\d\d))?\s*([ap])m\s+(?:([a-z]{3})[a-z]*\s+)?(\d{1,2})\s+([a-z]{3})[a-z]*(?:\s+(\d{4}))?', re.I)
MONTHS = ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec')
DAYS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')


def restoration(text, start):
    """The estimated restoration time in an alert's text, or None. The text has no year, so take the first such day after the start."""
    found = RESTORED_BY.search(text or '')
    if not found or not start:
        return None
    hour, minute, half, weekday, day, month, year = found.groups()
    begin = datetime.fromisoformat(start.replace('Z', '+00:00'))
    first = begin.astimezone(NZ).year
    for candidate in [int(year)] if year else [first, first + 1]:
        try:
            end = datetime(candidate, MONTHS.index(month.lower()) + 1, int(day), int(hour) % 12 + 12 * (half.lower() == 'p'), int(minute or 0), tzinfo=NZ)
        except ValueError:
            continue
        if 1 <= int(hour) <= 12 and end >= begin and (not weekday or DAYS[end.weekday()] == weekday.lower()):
            return when(end.isoformat())
    return None


def explanation(alert):
    """The operator's own words in an alert: its description, or the note a cancellation may carry instead."""
    given = (' '.join((alert.findtext(path) or '').split()) for path in (f'{CAP}info/{CAP}description', f'{CAP}note'))
    return next(filter(None, given), None)


def read_alerts(details):
    """Every alert that is a real notice, with five facts: how a later one replaces it, how a later one refers to an earlier
    issue of it, whether it replaces any notice here, the names it refers to that are not here, and what the operator says in
    the alerts that cancel it."""
    alerts = []
    for link, text in details.items():
        try:
            alert = ET.fromstring(text)
        except ET.ParseError as exc:
            raise ValueError(f'CAP alert is not XML: {exc}') from exc
        if alert.tag != f'{CAP}alert':
            raise ValueError('CAP alert layout changed')
        # Test and exercise alerts are not outages; Ack and Error only answer another message.
        if alert.findtext(f'{CAP}status') == 'Actual' and alert.findtext(f'{CAP}msgType') not in ('Ack', 'Error'):
            alerts.append((link, alert))
    named = lambda alert: (alert.findtext(f'{CAP}sender'), alert.findtext(f'{CAP}identifier'))
    sent = lambda alert: when(alert.findtext(f'{CAP}sent')) or ''
    found, reissued, matched, gone, said = {}, {}, set(), {}, {}
    for link, alert in alerts:
        kind = alert.findtext(f'{CAP}msgType')
        if kind not in ('Cancel', 'Update'):
            continue
        gone[link] = []
        # Each reference is "sender,identifier,time sent".
        for sender, name, *issued in dict.fromkeys(tuple(item.split(',')) for item in (alert.findtext(f'{CAP}references') or '').split() if ',' in item):
            issue = when(issued[0]) if issued else None
            here = False
            for other, older in alerts:
                if other == link or named(older) != (sender, name):
                    continue
                # A reference names one issue. Without a time, it can only mean those sent before it.
                if sent(older) <= sent(alert) and issue in (None, sent(older)):
                    here = True
                    if kind == 'Cancel' and explanation(alert) not in (None, explanation(older), *said.setdefault(other, [])):
                        said[other].append(explanation(alert))
                    if found.get(other) != 'Cancel':
                        found[other] = kind
                else:  # An operator can send a notice again under the same name. An issue that is not named still stands.
                    reissued[other] = kind
            if here:
                matched.add(link)
            else:
                gone[link].append(f'{name} (the issue sent {issued[0]})' if issued else name)
    return [(link, alert, found.get(link), reissued.get(link), link in matched, gone.get(link, []), said.get(link, [])) for link, alert in alerts]


def parse_cap(utility, payload, meta, now):
    links = cap_links(payload['index'])
    meta['latest_data'] = ET.fromstring(payload['index']).findtext(f'{ATOM}updated')
    if len(links) > len(payload['details']):
        meta['partial_note'] = f'{len(links)} notices listed; only the first {len(payload["details"])} were read.'
    rows = []
    for link, alert, replaced_by, reissued, matched, gone, said in read_alerts(payload['details']):
        info = alert.find(f'{CAP}info')
        cancels = alert.findtext(f'{CAP}msgType') == 'Cancel'
        if replaced_by == 'Update' or (cancels and matched and not gone):
            continue  # The newer notice, or the notice now marked cancelled, is listed instead.
        about = ', '.join(gone)  # the notices it cancels that have left the feed
        if cancels and info is None:  # a cancellation need not repeat the details
            words = explanation(alert)
            rows.append(make(utility, meta, link.rsplit('/', 1)[-1].removesuffix('.xml'), 'cancelled', source_status='Cancel',
                             description=(f'{words} ' if words else '') + f'Cancels notice {about or "(not named)"}.' + ('' if words else ' The feed gives no other details.'),
                             planned=None, updated=alert.findtext(f'{CAP}sent'), cancels=gone))
            continue
        if info is None:
            raise ValueError('CAP alert layout changed')
        event = info.findtext(f'{CAP}event') or ''
        planned = 'planned' in event.lower() and 'unplanned' not in event.lower()
        # The alert's own expiry is not an end: once work starts it is moved to an hour after each request.
        text = (info.findtext(f'{CAP}description') or '').strip() or None
        start = when(info.findtext(f'{CAP}onset'))
        end = restoration(text, start)
        areas = [node.findtext(f'{CAP}areaDesc') or '' for node in info.findall(f'{CAP}area')]
        rings = [[tuple(map(float, pair.split(','))) for pair in node.text.split()] for node in info.findall(f'{CAP}area/{CAP}polygon') if node.text]
        centre = spots((sum(p[1] for p in ring) / len(ring), sum(p[0] for p in ring) / len(ring)) for ring in rings if ring)
        status = 'cancelled' if cancels or replaced_by == 'Cancel' else window(start, end, now) if planned else 'current'
        notes = {}
        begin = datetime.fromisoformat(start.replace('Z', '+00:00')).astimezone(NZ) if start else None
        date_only = planned and begin is not None and (begin.hour, begin.minute) == (0, 0)
        if date_only and status == 'current':
            status = 'unknown'
            notes['status_note'] = 'It is planned for today, but the start is given only as midnight, so the feed does not show if work has begun.'
        elif status == 'unknown':
            notes['status_note'] = ('Still in the operator\'s feed, but its estimated restoration time has passed. The feed does not say if power is back.' if end
                                    else 'Its start time has passed and the notice gives no restoration time this tool can read.')
        if reissued and not cancels and not replaced_by:
            notes['status_note'] = ' '.join(filter(None, [notes.get('status_note'), f'A later {"cancellation" if reissued == "Cancel" else "update"} names another issue of this notice, not this one.']))
        if said:
            text = ' '.join([f'The operator cancelled this notice: "{" ".join(said)}" The original notice said:', text or 'nothing.'])
        if cancels:
            notes['cancels'] = gone
            text = ' '.join(filter(None, [text or explanation(alert), about and f'Cancels notice {about}.']))
        if date_only:
            notes['start_note'] = 'The operator gives midnight as the start of planned work, which may mean only the date. Work may start later that day.'
        rows.append(make(utility, meta, link.rsplit('/', 1)[-1].removesuffix('.xml'), status, start=start, end=end,
                         area=', '.join(areas), geometry=centre, description=text,
                         planned=planned, source_status=event, updated=alert.findtext(f'{CAP}sent'),
                         alert_expires=when(info.findtext(f'{CAP}expires')), **notes))
    return rows


def parse_mainpower(utility, payload, meta, now):
    need(payload, 'planned_jobs', 'current_outages')
    rows, live = [], set()
    clock = '%d/%m/%Y %H:%M'
    for job in payload['current_outages'].values():
        need(job, 'JobId', 'Type', 'Area', 'CustomersOff', 'StartTime', 'EndTime')
        live.add(job['JobId'])
        steps = [step.get('properties', {}) for step in (job.get('steps') or {}).values()]
        places = spots((s.get('Lon'), s.get('Lat')) for s in steps if s.get('Status') != 'Restored')
        rows.append(make(utility, meta, job['JobId'], 'current', start=when(job['StartTime'], form=clock),
                         end=when(job['EndTime'], form=clock), area=job['Area'], geometry=places,
                         customers=job['CustomersOff'], description=job.get('Updates') or job.get('Reason'),
                         planned=job['Type'] == 'Outage-Planned', source_status=job['Type'],
                         customers_restored=job.get('CustomersRestored')))
    for job in payload['planned_jobs'].values():
        need(job, 'JobId', 'Status', 'Area', 'CustomersOff', 'PlannedStartTime', 'PlannedEndTime')
        if job['JobId'] in live:
            continue  # Already under way and listed above.
        start, end = when(job['PlannedStartTime'], form=clock), when(job['PlannedEndTime'], form=clock)
        state = str(job['Status']).lower()
        status = 'resolved' if state == 'complete' else 'cancelled' if 'cancel' in state else window(start, end, now)
        found = {'status': status} if 'progress' in state else unlisted(status)
        plans = [plan.get('properties', {}) for plan in (job.get('plans') or {}).values()]
        rows.append(make(utility, meta, job['JobId'], **found, start=start, end=end, area=job['Area'],
                         geometry=spots((p.get('Lon'), p.get('Lat')) for p in plans), customers=job['CustomersOff'],
                         description=job.get('Reason'), planned=True, source_status=job['Status'],
                         alternate_start=when(job.get('AlternateStartTime'), form=clock),
                         alternate_end=when(job.get('AlternateEndTime'), form=clock)))
    return rows


def parse_eanetworks(utility, payload, meta, now):
    rows, seen = [], set()
    for tab in ('current', 'planned'):
        for item in rows_of(need(payload[tab], 'outages')['outages']):
            need(item, 'incident_id', 'outage_type', 'status', 'start_time', 'estimated_end_time', 'total_affected_customers')
            if item['incident_id'] in seen:
                continue
            seen.add(item['incident_id'])
            planned = item['outage_type'] == 'PLANNED_OUTAGE'
            moved = bool(item.get('postponed')) and bool(item.get('alternate_start_date'))
            # Times carry no zone; they are UTC (daytime work appears as 20:30 to 01:30).
            start = when(item['alternate_start_date'] if moved else item['start_time'], timezone.utc)
            end = when(item.get('alternate_end_date') if moved else item['estimated_end_time'], timezone.utc)
            state = str(item['status']).upper()
            if 'CANCEL' in state:
                status = 'cancelled'
            elif item.get('end_time') or state in ('COMPLETED', 'COMPLETE', 'RESTORED', 'CLOSED'):
                status = 'resolved'
            else:
                status = window(start, end, now)
            if tab == 'current' and status in ('current', 'unknown', 'planned') and not (moved and status == 'planned'):
                status = 'current'  # On the list of what is off now, even past its estimate; a job moved to a later day is not.
            found = {'status': status} if tab == 'current' or 'PROGRESS' in state else unlisted(status)
            rows.append(make(utility, meta, item['incident_id'], **found, start=start, end=end,
                             area=item.get('streets_affected') or item.get('name'),
                             geometry=spot(item.get('longitude'), item.get('latitude')),
                             customers=item['total_affected_customers'], description=item.get('reason'), planned=planned,
                             source_status=item['status'], customers_off_now=item.get('current_affected_customers'),
                             alternate_date_used=moved, updated=when(item.get('updated_at'), timezone.utc)))
    return rows


def unwrap(value):
    """Undo Livewire's [value, {"s": type}] wrapping."""
    if isinstance(value, list):
        if len(value) == 2 and isinstance(value[1], dict) and 's' in value[1]:
            return unwrap(value[0])
        return [unwrap(item) for item in value]
    if isinstance(value, dict):
        return {key: unwrap(item) for key, item in value.items()}
    return value


def parse_northpower(utility, page, meta, now):
    state = None
    for raw in re.findall(r'wire:snapshot="([^"]*)"', page):
        snapshot = json.loads(html.unescape(raw))
        if snapshot.get('memo', {}).get('name') == 'home':
            state = unwrap(snapshot.get('data'))
    if state is None:
        raise ValueError('Northpower page no longer embeds its outage list')
    need(state, 'plannedElectricityOutages', 'unplannedElectricityOutages', 'unplannedFibreOutages', 'outageState')
    counts = state['outageState']
    faults = rows_of(state['unplannedElectricityOutages'])
    fibre = rows_of(state['unplannedFibreOutages'])
    for name, listed, key in (('unplannedElectricityOutagesMeta', faults, 'countUnplanned'),
                              ('unplannedFibreOutagesMeta', fibre, 'countUnplannedFibre')):
        if need(need(counts, name)[name], key)[key] != len(listed):
            raise ValueError('Northpower outage count disagrees with its list')
    meta['latest_data'] = counts['unplannedElectricityOutagesMeta'].get('lastUpdated')
    by_day = state['plannedElectricityOutages'] or {}
    work = [item for day in (by_day.values() if isinstance(by_day, dict) else [by_day]) for item in rows_of(day)]
    rows = []
    for item in work:
        need(item, 'caseNumber', 'outageStartDate', 'outageEndDate', 'publicStatus', 'customerCount')
        start, end = when(item['outageStartDate']), when(item['outageEndDate'])
        state_text = str(item['publicStatus']).lower()
        status = 'cancelled' if 'cancel' in state_text else 'resolved' if re.search('complete|restored', state_text) else window(start, end, now)
        rows.append(make(utility, meta, item['caseNumber'], status, start=start, end=end,
                         area=item.get('localityDescription') or item.get('title'), customers=item['customerCount'],
                         description=item.get('shutdownReason'), planned=True, source_status=item['publicStatus'],
                         updated=when(item.get('updatedDate'))))
    for kind, group in (('power_outage', faults), ('fibre_outage', fibre)):
        for item in group:
            identifier = item.get('incidentRef') or item.get('caseNumber') or item.get('id')
            rows.append(make(utility, meta, identifier, 'current', kind=kind,
                             start=when(item.get('faultStartTime') or item.get('createdDate')), area=item.get('localityDescription') or item.get('title'),
                             customers=item.get('publicCustomerCount'), description=item.get('publicNotes') or item.get('publicCause'),
                             source_status=item.get('trackerStatus'), updated=when(item.get('updatedDate'))))
    return rows


def firstlight_times(day, span):
    date = datetime.strptime(day, '%a, %d %b %Y')
    parts = re.fullmatch(r'(\d{1,2}:\d{2} [AP]M) - (\d{1,2}:\d{2} [AP]M)', span or '')
    if not parts:
        return None, None
    begin, finish = (datetime.combine(date, datetime.strptime(part, '%I:%M %p').time()) for part in parts.groups())
    if finish <= begin:
        finish += timedelta(days=1)
    return when(begin.isoformat()), when(finish.isoformat())


def parse_firstlight(utility, page, meta, now):
    heads = [words(cell) for cell in re.findall(r'<th[^>]*>(.*?)</th>', page, re.S)]
    if heads[:9] != ['Status', 'Ref', 'Date', 'Duration', 'Affected Area', 'Customers', 'Reason', 'Notice', 'Alternative Date']:
        raise ValueError('Firstlight outage table columns changed')
    totals = [int(n) for n in re.findall(r'class="region-count"[^>]*>(\d+)<', page)]
    stamp = re.search(r'Last updated: </span>.*?<span>([^<]+)</span>', page, re.S)
    if not totals or not stamp:
        raise ValueError('Firstlight page no longer shows its totals or update time')
    meta['latest_data'] = when(stamp.group(1).strip(), form='%d %B %Y - %I:%M %p')
    rows = []
    for region, state, body in re.findall(r'<tr class="outage-table-row" data-region="([^"]*)" data-status="([^"]*)"[^>]*>(.*?)</tr>', page, re.S):
        cells = [words(cell) for cell in re.findall(r'<td[^>]*>(.*?)</td>', body, re.S)]
        if len(cells) != 9:
            raise ValueError('Firstlight outage row changed')
        if not cells[1] and not region:
            continue  # The page carries one blank template row dated 1970.
        notice = cells[7] or ''
        moved = bool(re.search(r'moved to alternate|alternate day', notice, re.I)) and cells[8] not in (None, '-')
        start, end = firstlight_times(cells[8] if moved else cells[2], cells[3])
        if state not in ('planned', 'unplanned'):
            raise ValueError(f'unrecognised Firstlight status: {state}')
        if 'cancel' in notice.lower():
            status = 'cancelled'
        elif 'restored' in notice.lower():
            status = 'resolved'
        else:
            status = window(start, end, now) if state == 'planned' else 'current'
        rows.append(make(utility, meta, cells[1], status, start=start, end=end, area=f'{region}: {cells[4] or "area not given"}',
                         customers=cells[5], description=cells[6], planned=state == 'planned', source_status=notice or None,
                         alternate_date_used=moved))
    if len(rows) != sum(totals):
        raise ValueError(f'Firstlight lists {sum(totals)} outages but {len(rows)} were read')
    return rows


def parse_networkwaitaki(utility, payload, meta, now):
    if payload.get('error'):
        raise ValueError('Network Waitaki map layer returned an error')
    if payload.get('exceededTransferLimit'):
        raise ValueError('Network Waitaki returned only part of its list')
    rows = []
    for feature in rows_of(need(payload, 'features')['features']):
        item = need(need(feature, 'attributes')['attributes'], 'OBJECTID', 'Type_of_Outage', 'Start_Time', 'End_Time')
        if item['Type_of_Outage'] not in ('Planned Outage', 'Unplanned Outage'):
            continue  # Drafts are not published notices.
        start, end = (datetime.fromtimestamp(item[key] / 1000, timezone.utc).isoformat().replace('+00:00', 'Z')
                      if item[key] else None for key in ('Start_Time', 'End_Time'))
        planned = item['Type_of_Outage'] == 'Planned Outage'
        centre = feature.get('centroid') or {}
        rows.append(make(utility, meta, item['OBJECTID'], window(start, end, now) if planned or end else 'current', start=start, end=end,
                         area=item.get('Outage_AreasAffected') or item.get('Outage_Description'),
                         geometry=spot(centre.get('x'), centre.get('y')), description=item.get('Outage_Description'),
                         planned=planned, source_status=item['Type_of_Outage']))
    return rows


def parse_electra(utility, payload, meta, now):
    rows = []
    for item in rows_of(need(payload, 'outages')['outages']):
        need(item, 'id', 'type', 'status', 'startTime', 'estimatedRestoration', 'customersAffected')
        start, end = when(item['startTime']), when(item['endTime'] if item.get('endTime') else item['estimatedRestoration'])
        planned = item['type'] == 'planned'
        state = str(item['status']).lower()
        if 'cancel' in state:
            status = 'cancelled'
        elif item.get('endTime') or 'restored' in state or 'complete' in state:
            status = 'resolved'
        else:
            status = window(start, end, now) if planned else 'current'
        centre = item.get('centre') or {}
        rows.append(make(utility, meta, item['id'], status, start=start, end=end,
                         area=': '.join(filter(None, (words(item.get('areasAffected')), words(item.get('streetsAffected'))))),
                         geometry=spot(centre.get('lng'), centre.get('lat')), customers=item['customersAffected'],
                         description=item.get('cause'), planned=planned, source_status=item['status'], updated=when(item.get('updatedTime'))))
    return rows


def parse_networktasman(utility, payload, meta, now):
    rows = []
    for item in rows_of(payload):
        need(item, 'OutageReference', 'OutageType', 'OutageArea', 'StartTime', 'FinishTime', 'PlannedAltEnabled', 'CustomersAffected', 'Restored')
        moved = bool(item['PlannedAltEnabled'])
        start = when(item.get('AltStartTime') if moved else item['StartTime'])
        end = when(item.get('AltFinishTime') if moved else item['FinishTime'])
        planned = str(item['OutageType']).lower() == 'planned'
        status = 'resolved' if item['Restored'] else window(start, end, now) if planned else 'current'
        rows.append(make(utility, meta, item['OutageReference'], status, start=start, end=end, area=item['OutageArea'],
                         customers=item['CustomersAffected'], description=item.get('Reason'), planned=planned,
                         source_status=item.get('AlertStatus'), alternate_date_used=moved, updated=when(item.get('LastUpdated'))))
    return rows


PARSERS = {
    'waipa': parse_cap, 'alpine': parse_cap, 'mainpower': parse_mainpower, 'eanetworks': parse_eanetworks,
    'northpower': parse_northpower, 'firstlight': parse_firstlight, 'networkwaitaki': parse_networkwaitaki,
    'electra': parse_electra, 'networktasman': parse_networktasman,
}


def parse(utility, payload, meta, now):
    # Every row carries the feed's provenance; the parser may add latest_data to it first.
    rows = PARSERS[utility](utility, payload, meta, now)
    for row in rows:
        if 'progress' in str(row['source_status']).lower() and (row['status'] == 'unknown' or row['status'] == 'planned' and not row.get('alternate_date_used')):
            row['status'] = 'current'  # The operator says work is under way; its published times are only estimates.
        if row['status'] == 'current' and row['end'] and datetime.fromisoformat(row['end'].replace('Z', '+00:00')) < now:
            row['expected_end_passed'] = True  # Still listed by the operator after its own estimate.
    return rows
