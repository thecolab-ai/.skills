#!/usr/bin/env python3
"""Keyless, read-only NZ power, water and rail outage feeds and Auckland rail calendars."""
from __future__ import annotations

import argparse
import calendar
import html
import json
import math
import pathlib
import re
import sys
import unicodedata
import urllib.parse
import zlib
from datetime import date, datetime, timezone

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope
from rail_calendar import parse_pdf

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / 'lib'))
import json_reply  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402
import power_feeds  # noqa: E402

SOURCES = {
    'watercare': {
        'publisher': 'Watercare Services Limited',
        'source_url': 'https://webapi.watercare.co.nz/faults-outages/content',
        'page_url': 'https://www.watercare.co.nz/home/faults-and-outages',
        'access': 'supported', 'coverage': 'Auckland', 'spatial': True,
        'note': 'Public JSON fault and planned shutdown list; point locations, no affected-property count.',
    },
    'vector': {
        'publisher': 'Vector Limited', 'source_url': 'https://help.vector.co.nz/',
        'access': 'unsupported', 'coverage': 'Auckland', 'spatial': False,
        'note': 'Verified public HTML is a client-rendered shell. No keyless outage feed verified; use the official map, or the nz-electricity skill.',
    },
    'wellington': {
        'publisher': 'Wellington Electricity Lines Limited',
        'source_url': 'https://www.welectricity.co.nz/outages/getalloutages',
        'page_url': 'https://www.welectricity.co.nz/outages/',
        'access': 'supported', 'coverage': 'Wellington region', 'spatial': True,
        'note': 'Public JSON served as text/html; includes planned, cancelled and recently resolved outages.',
    },
    'kiwirail': {
        'publisher': 'KiwiRail',
        'source_url': 'https://www.kiwirail.co.nz/network-investment/where-we-are-working/search/',
        'page_url': 'https://www.kiwirail.co.nz/network-investment/where-we-are-working/',
        'access': 'supported', 'coverage': 'KiwiRail network (Auckland and Wellington works listed)', 'spatial': False,
        'licence': 'Copyright KiwiRail; no dataset-specific reuse licence stated',
        'note': 'Public project search JSON (in-progress and upcoming works lasting three nights or more), not passenger service closures. Coordinates are not read.',
    },
    'kiwirail-calendar': {
        'publisher': 'KiwiRail',
        'source_url': 'https://www.kiwirail.co.nz/assets/Uploads/Our-network/Our-regions/Auckland-Metro-Rail/BOL-Calendar-for-website_new.pdf',
        'access': 'withdrawn', 'coverage': 'Auckland metro rail', 'spatial': False,
        'licence': 'Copyright KiwiRail; no PDF-specific reuse licence stated',
        'note': 'KiwiRail has taken this PDF down; rail-closures says so, or reads it if it returns. Colour-coded PDF: verified version covers January–May 2026 only, published 2 February 2026; schedules can change.',
    },
    'powernet': {
        'publisher': 'PowerNet', 'source_url': 'https://powernet.co.nz/wp-json/pnl/v2/future',
        'terms_url': 'https://powernet.co.nz/terms-of-use/',
        'access': 'permission_required', 'coverage': 'Lower South Island', 'spatial': False,
        'licence': 'PowerNet Terms of Use sections 2.2 and 3.2: written consent required except as permitted by law',
        'note': 'Keyless JSON verified, but automated content use disabled because published terms require consent.',
    },
    'counties': {
        'publisher': 'Counties Energy',
        'source_url': 'https://api.integration.countiesenergy.co.nz/user/v1.0/outages',
        'page_url': 'https://app.countiesenergy.co.nz/',
        'access': 'blocked', 'coverage': 'Southern Auckland and northern Waikato', 'spatial': False,
        'licence': 'Proprietary; catalogue notes written permission required to reproduce content',
        'note': 'Catalogue API probe was HTTP 403; this build also could not access app robots.txt. Fetching disabled here; the nz-electricity skill has an adapter.',
    },
}
SOURCES.update(power_feeds.FEEDS)
POWER = ('wellington', *power_feeds.FEEDS)
SOURCE_URL = SOURCES['watercare']['source_url']
PUBLISHER = 'Watercare, Wellington Electricity and KiwiRail'
CALENDAR_GONE = ('KiwiRail has taken down its rail closure calendar (it covered January to May 2026). This does not mean '
                 'trains are running. See Auckland Transport: https://at.govt.nz/RailClosures')
MAX_RECORDS = 10000
ALLOWED_HOSTS = {'webapi.watercare.co.nz', 'www.welectricity.co.nz', 'www.kiwirail.co.nz'}


class InputError(ValueError):
    """Invalid command arguments."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class SourceError(Exception):
    def __init__(self, code, message, retry_after=None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


def source_meta(utility):
    source = SOURCES[utility]
    return provenance(source['source_url'], source['publisher'], licence=source.get('licence'))


def fetch(utility, *, binary=False):
    url = SOURCES[utility]['source_url']
    try:
        if utility in power_feeds.FEEDS:
            return power_feeds.fetch(utility)
        if binary:
            return nzfetch.fetch_bytes(url, timeout=10, allowed_hosts=ALLOWED_HOSTS)[0]
        if utility == 'kiwirail':
            return fetch_kiwirail(url)
        return fetch_json(url)
    except nzfetch.RateLimited as exc:
        raise SourceError(4, f'network error: rate limited by {utility}', exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SourceError(4, f'network error: {utility} blocked this request') from exc
    except (json_reply.UnreadableReply, nzfetch.InvalidCompressedBody) as exc:
        raise SourceError(6, f'source schema failure: {utility} answered, but the reply is empty or is not its data') from exc
    except nzfetch.FetchError as exc:
        # Keep messages bounded and avoid returning proxy/configuration details.
        status = re.match(r'HTTP \d{3}', str(exc))
        if utility == 'kiwirail-calendar' and status and status.group(0) in ('HTTP 404', 'HTTP 410') and not exc.limited:
            raise SourceError(7, CALENDAR_GONE) from exc
        reason = status.group(0) if status else type(exc).__name__
        raise SourceError(5, f'network error: {utility} source unavailable ({reason})') from exc


def fetch_json(url):
    return json_reply.fetch_json(url, timeout=10, allowed_hosts=ALLOWED_HOSTS)


def fetch_kiwirail(url):
    """Fetch each status filter, following the search's `start` offset pagination (bounded)."""
    pages = {}
    for status in KIWIRAIL_STATUSES:
        pages[status], offset = [], 0
        for _ in range(KIWIRAIL_MAX_PAGES):
            query = {'status': status, **({'start': offset} if offset else {})}
            page = fetch_json(url + '?' + urllib.parse.urlencode(query))
            pages[status].append(page)
            total, cards = kiwirail_cards(page, status)
            offset += len(cards)
            if not cards or offset >= total:
                break
    return pages


def require_row(row, fields):
    if not isinstance(row, dict) or not set(fields) <= row.keys():
        raise ValueError('source record is missing required fields: ' + ', '.join(fields))


def require_list(value):
    if not isinstance(value, list) or len(value) > MAX_RECORDS:
        raise ValueError('source must return a bounded record array')
    return value


def iso_time(value, *, local=False):
    if value is None or value == '':
        return None
    if not isinstance(value, str):
        raise ValueError('source timestamp must be a string')
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        if not local:
            raise ValueError('source UTC timestamp has no timezone')
        result = result.replace(tzinfo=nztime.NZ)
    return result.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def point(location):
    if location is None:
        return None
    require_row(location, ('lat', 'lng'))
    lat, lon = location['lat'], location['lng']
    if lat is None or lon is None:
        return None
    if isinstance(lat, bool) or isinstance(lon, bool):
        raise ValueError('source coordinates must be numeric')
    lat, lon = float(lat), float(lon)
    if not (math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError('source coordinates are outside WGS84')
    return {'type': 'Point', 'coordinates': [lon, lat]}


def count(value):
    if value is None or value == '':
        return None
    number = int(value)
    if isinstance(value, bool) or number < 0 or float(value) != number:
        raise ValueError('source affected count must be a non-negative integer')
    return number


def record(utility, meta, *, identifier, kind, status, start=None, end=None, area=None,
           geometry=None, affected_count=None, description=None, **extras):
    if identifier is None or not isinstance(identifier, (str, int)) or isinstance(identifier, bool):
        raise ValueError('source record identifier must be a string or integer')
    if area is not None and not isinstance(area, str):
        raise ValueError('source area must be text or null')
    if description is not None and not isinstance(description, str):
        raise ValueError('source description must be text or null')
    return {
        'utility': utility, 'id': str(identifier), 'kind': kind, 'status': status,
        'start': start, 'end': end, 'area': area, 'geometry': geometry,
        'affected_count': affected_count, 'description': description, **extras, **meta,
    }


def window_status(start, end, now):
    if start and datetime.fromisoformat(start.replace('Z', '+00:00')) > now:
        return 'planned'
    if start and end and datetime.fromisoformat(end.replace('Z', '+00:00')) >= now:
        return 'current'
    return 'unknown'  # An estimated end is not evidence of restoration.


def parse_watercare(payload, meta, now):
    rows = []
    for row in require_list(payload):
        require_row(row, ('id', 'name', 'type', 'start_time', 'estimated_resolution_time', 'location', 'updatedAt'))
        if row['type'] not in ('planned', 'unplanned'):
            raise ValueError('unrecognised Watercare outage type')
        location = row['location']
        if location is not None:
            require_row(location, ('coordinates',))
        start, end = iso_time(row['start_time']), iso_time(row['estimated_resolution_time'])
        status = 'current' if row['type'] == 'unplanned' else window_status(start, end, now)
        item = record('watercare', meta, identifier=row['id'], kind='water_outage', status=status,
                      start=start, end=end, area=row.get('address') or row['name'],
                      geometry=point(location['coordinates']) if location else None,
                      description=row.get('description'), source_status=row['type'], end_is_estimate=True)
        if row['updatedAt']:
            iso_time(row['updatedAt'])
            item['latest_data'] = row['updatedAt']
        rows.append(item)
    return rows


def parse_wellington(payload, meta, now):
    require_row(payload, ('plannedOutages', 'unplannedOutages'))
    rows = []
    for category in ('plannedOutages', 'unplannedOutages'):
        for row in require_list(payload[category]):
            require_row(row, ('id', 'type', 'status', 'timeBasedStatus', 'location', 'suburbsText'))
            planned = category == 'plannedOutages'
            if row['type'] != ('planned' if planned else 'unplanned'):
                raise ValueError('Wellington outage type disagrees with its array')
            if planned:
                require_row(row, ('outageStartDateTime', 'outageEndDateTime', 'customersAffected', 'useAlternateDate'))
                alternate = row['useAlternateDate']
                if alternate not in (0, 1, False, True):
                    raise ValueError('Wellington alternate-date flag is unsupported')
                if alternate:
                    require_row(row, ('alternateStartDateTime', 'alternateEndDateTime'))
                start = iso_time(row['alternateStartDateTime'] if alternate else row['outageStartDateTime'], local=True)
                end = iso_time(row['alternateEndDateTime'] if alternate else row['outageEndDateTime'], local=True)
                affected = count(row['customersAffected'])
                description = row.get('reasonForOutage')
                status = window_status(start, end, now)
                if status == 'unknown' and str(row['timeBasedStatus']).lower() in ('current', 'active'):
                    status = 'current'  # Still listed as under way after its own estimate.
            else:
                require_row(row, ('timeOfFault', 'lastUpdatedEta', 'lastUpdatedCustomersAffected', 'lastUpdatedTime'))
                start, end = iso_time(row['timeOfFault'], local=True), iso_time(row['lastUpdatedEta'], local=True)
                affected = count(row['lastUpdatedCustomersAffected'])
                description = row.get('lastUpdatedComments')
                status = 'current' if str(row['timeBasedStatus']).lower() in ('current', 'active') else 'unknown'
            state = str(row['status']).lower()
            if state in ('cancelled', 'canceled'):
                status = 'cancelled'
            elif state in ('closed', 'completed', 'restored'):
                status = 'resolved'
            item = record('wellington', meta, identifier=row['id'], kind='power_outage', status=status,
                          start=start, end=end, area=row['suburbsText'], geometry=point(row['location']),
                          affected_count=affected, description=description, source_status=row['status'],
                          source_time_status=row['timeBasedStatus'], end_is_estimate=not planned,
                          alternate_date_used=bool(row.get('useAlternateDate', False)))
            if row.get('lastUpdatedTime'):
                iso_time(row['lastUpdatedTime'], local=True)
                item['latest_data'] = row['lastUpdatedTime']
            rows.append(item)
    return rows


KIWIRAIL_STATUSES = {'in-progress': 'current', 'upcoming': 'planned'}
KIWIRAIL_MAX_PAGES = 10
KIWIRAIL_ORIGIN = 'https://www.kiwirail.co.nz'
MONTHS = {name.lower(): number for number, name in enumerate(calendar.month_name) if name}


def kiwirail_text(value):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', value))).strip()


def kiwirail_date(value):
    match = re.fullmatch(r'([A-Za-z]+) (\d{1,2}), (20\d{2})', value.strip())
    if not match or match.group(1).lower() not in MONTHS:
        raise ValueError('unrecognised date')
    return date(int(match.group(3)), MONTHS[match.group(1).lower()], int(match.group(2)))


def kiwirail_cards(page, status):
    """Return (published total, cards) for one page of the project search JSON."""
    require_row(page, ('results', 'pagination', 'summary'))
    if page.get('error'):
        raise SourceError(5, 'network error: kiwirail search reported an upstream error')
    if not all(isinstance(page[key], str) for key in ('results', 'pagination', 'summary')):
        raise ValueError('KiwiRail project search fields must be HTML text')
    summary = kiwirail_text(page['summary'])
    total = re.fullmatch(r'(\d{1,4}) results? found', summary)
    if total is None and not re.fullmatch(r'(?i)no results? found\.?', summary):
        raise ValueError('KiwiRail project search summary changed')
    count_value = int(total.group(1)) if total else 0
    chunks = re.split(r'<div class="card [^"]*card--project[^"]*"', page['results'])
    if count_value == 0 and len(chunks) == 1:
        lead_text = kiwirail_text(chunks[0])
        if not lead_text or (
            '<div class="card' not in chunks[0].lower()
            and re.search(r'\bno\b.*\b(results?|projects?|works?)\b|\b0\s+results?\b', lead_text, re.I)
        ):
            return 0, []
        raise ValueError('KiwiRail project cards changed')
    if chunks[0].strip():
        raise ValueError('KiwiRail project cards changed')
    cards = []
    for chunk in chunks[1:]:
        badge = re.search(r'status-badge--([a-z-]+)', chunk)
        link = re.search(r'<a class="card__link" href="([^"]+)"[^>]*>(.*?)</a>', chunk, re.S)
        if not badge or not link or not kiwirail_text(link.group(2)):
            raise ValueError('KiwiRail project card is missing its status, title or link')
        if badge.group(1) != status:
            raise ValueError('KiwiRail project search ignored its status filter')
        href = html.unescape(link.group(1))
        if href.startswith('/'):
            href = KIWIRAIL_ORIGIN + href
        if not href.startswith(KIWIRAIL_ORIGIN + '/'):
            raise ValueError('KiwiRail project link is not on the official host')
        dates = re.search(r'<span class="card__date">(.*?)</span>', chunk, re.S)
        tags = [kiwirail_text(tag) for tag in re.findall(r'<li class="card__tag">(.*?)</li>', chunk, re.S)]
        cards.append({'status': badge.group(1), 'title': kiwirail_text(link.group(2)), 'link': href,
                      'date_text': kiwirail_text(dates.group(1)) if dates else None, 'tags': [tag for tag in tags if tag]})
    if count_value < len(cards) or (count_value > len(cards) and not page['pagination'].strip()):
        raise ValueError('KiwiRail project count disagrees with its summary')
    return count_value, cards


def parse_works(pages, meta, now=None):
    """Normalise KiwiRail "Where we are working" project cards (in progress and upcoming)."""
    now = now or datetime.now(timezone.utc)
    if not isinstance(pages, dict) or set(pages) != set(KIWIRAIL_STATUSES):
        raise ValueError('KiwiRail project search pages are missing')
    rows, seen = [], set()
    for status, status_pages in pages.items():
        if not isinstance(status_pages, list) or not status_pages:
            raise ValueError('KiwiRail project search pages are missing')
        cards, total = [], None
        for page in status_pages:
            page_total, page_cards = kiwirail_cards(page, status)
            total = page_total if total is None else total
            cards.extend(page_cards)
        if total != len(cards):
            raise ValueError('KiwiRail project count disagrees with its summary')
        for card in cards:
            identifier = card['link'].rstrip('/').rsplit('/', 1)[-1]
            if identifier in seen:
                continue  # A project can change status between the two bounded requests.
            seen.add(identifier)
            start = end = None
            parts = re.split(r'\s+[\u2013\u2014-]\s+', card['date_text'] or '')
            try:
                if len(parts) in (1, 2) and parts[0]:
                    start = kiwirail_date(parts[0]).isoformat()
                    end = kiwirail_date(parts[1]).isoformat() if len(parts) == 2 else None
                    if end and end < start:
                        start = end = None
            except ValueError:
                start = end = None  # Keep the published text; never guess a date.
            row_status = KIWIRAIL_STATUSES[status]
            if start and end:
                row_status = window_status(iso_time(start + 'T00:00:00', local=True),
                                           iso_time(end + 'T23:59:59.999999', local=True), now)
                if row_status == 'unknown' and status == 'in-progress':
                    row_status = 'current'  # KiwiRail still lists it as in progress after its published end.
            rows.append(record('kiwirail', meta, identifier=identifier, kind='rail_work', status=row_status,
                               start=start, end=end, area=card['title'], description=card['title'],
                               date_precision='day' if start else None, date_text=card['date_text'],
                               source_status=status, tags=card['tags'], notice_links=[card['link']],
                               passenger_closure_confirmed=False))
    return rows


def parse_calendar(body, meta):
    calendar_data = parse_pdf(body)
    meta.update({key: calendar_data[key] for key in ('latest_data', 'coverage_start', 'coverage_end')})
    meta['note'] = 'Calendar coverage only; empty results outside coverage do not mean no closures. Dates are inclusive NZ calendar days, not exact operating hours.'
    return [record('kiwirail', meta, identifier='calendar-' + item['date'], kind=item['kind'],
                   status='planned', start=item['date'], end=item['date'], area='Auckland metro rail',
                   date_precision='day', source_status='published_schedule') for item in calendar_data['closures']]


def current_basis(row):
    """Whether the operator says it is under way, or only the published time says it should be."""
    label = str(row.get('source_status') or '').lower()
    if row['utility'] == 'watercare':
        listed = label == 'unplanned'
    elif row['utility'] == 'wellington':
        listed = str(row['source_time_status']).lower() in ('current', 'active')
    elif row['utility'] == 'kiwirail':
        listed = label == 'in-progress'
    else:  # MainPower and EA Networks list what is off now, so their planned work is current only when listed.
        listed = not row['planned_work'] or row['utility'] in ('mainpower', 'eanetworks') or 'progress' in label
    return 'operator' if listed else 'published_time'


def load(utility):
    source = SOURCES[utility]
    if source['access'] not in ('supported', 'withdrawn'):
        code = 4 if source['access'] == 'blocked' else 7
        raise SourceError(code, source['note'])
    meta = source_meta(utility)
    payload = fetch(utility, binary=utility == 'kiwirail-calendar')
    now = datetime.now(timezone.utc)
    if utility in power_feeds.FEEDS:
        rows = power_feeds.parse(utility, payload, meta, now)
    elif utility == 'watercare':
        rows = parse_watercare(payload, meta, now)
    elif utility == 'wellington':
        rows = parse_wellington(payload, meta, now)
    elif utility == 'kiwirail':
        rows = parse_works(payload, meta, now)
    else:
        rows = parse_calendar(payload, meta)
    for row in rows:
        if row['status'] == 'current':
            row['current_basis'] = current_basis(row)
            if end_passed(row):
                row['expected_end_passed'] = True
    return rows, meta


def load_power(meta):
    """Read every keyless power feed. One failed network is named, not hidden and not fatal."""
    rows, checked, failed, notes = [], [], {}, []
    errors = []
    for key in POWER:
        name = SOURCES[key]['publisher']
        try:
            found, source = load(key)
        except (SourceError, ValueError, TypeError, KeyError) as exc:
            failed[name] = str(exc) if isinstance(exc, SourceError) else f'source schema failure: {exc}'
            errors.append(exc)
            continue
        checked.append(name)
        rows.extend(found)
        if source.get('partial_note'):
            notes.append(f'{name}: {source["partial_note"]}')
    if not checked:
        codes = {exc.code if isinstance(exc, SourceError) else 6 for exc in errors}
        raise SourceError(codes.pop() if len(codes) == 1 else 5, 'network error: no power network could be read: '
                          + '; '.join(f'{name}: {why}' for name, why in failed.items()))
    meta.update(networks_checked=checked, networks_failed=failed, networks_not_covered=power_feeds.NOT_COVERED,
                complete=not failed and not notes)
    if notes:
        meta['partial_notes'] = notes
    return rows


def coverage(meta, utility, rows):
    """Say what was asked, so an empty list is not read as 'no outage'."""
    if utility == 'power':
        names = meta['networks_checked']
    else:
        names = meta['networks_checked'] = [SOURCES[key]['publisher'] for key in (('watercare', 'wellington') if utility == 'all' else (utility,))]
    if not rows:
        meta['empty_note'] = (f'No matching notice from: {", ".join(names)}. This is not proof that supply is on. '
                              'Faults may be unlisted, and other networks were not checked.')


def near_point(value):
    try:
        lon, lat = map(float, value.split(','))
    except ValueError as exc:
        raise argparse.ArgumentTypeError('--near must be lon,lat in WGS84') from exc
    if not (math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
        raise argparse.ArgumentTypeError('--near must contain finite WGS84 coordinates')
    return lon, lat


def radius(value):
    try:
        distance = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('--radius must be a positive distance in km') from exc
    if not math.isfinite(distance) or not 0 < distance <= 20000:
        raise argparse.ArgumentTypeError('--radius must be greater than 0 and at most 20000 km')
    return distance


def iso_date(value):
    try:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            raise ValueError()
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise argparse.ArgumentTypeError('dates must be YYYY-MM-DD') from exc


def plain(text):
    folded = unicodedata.normalize('NFKD', text)
    return ' '.join(''.join(c for c in folded if not unicodedata.combining(c)).casefold().split())


def distance_km(first, second):
    lon1, lat1, lon2, lat2 = map(math.radians, (*first, *second))
    value = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(min(1, max(0, value))))


def places(row):
    """Every published point of a notice."""
    where = row['geometry']['coordinates']
    return where if row['geometry']['type'] == 'MultiPoint' else [where]


def end_passed(row):
    """True only when the notice publishes an end and that time has gone."""
    if not row['end']:
        return False
    now = datetime.now(timezone.utc)
    if len(row['end']) == 10:  # a date with no time
        return row['end'] < now.astimezone(nztime.NZ).date().isoformat()
    return datetime.fromisoformat(row['end'].replace('Z', '+00:00')) < now


def filter_rows(rows, args, meta):
    if getattr(args, 'area', None):
        wanted = plain(args.area)
        rows = [row for row in rows if wanted in plain(f'{row["area"] or ""} {row["description"] or ""}')]
    if getattr(args, 'status', None):
        rows = [row for row in rows if row['status'] in (args.status, 'unknown')]
    if getattr(args, 'bbox', None) or args.command == 'near':
        meta['excluded_unlocated'] = sum(row['geometry'] is None for row in rows)
        rows = [row for row in rows if row['geometry'] is not None]
    if getattr(args, 'bbox', None):
        left, bottom, right, top = args.bbox
        rows = [row for row in rows if any(left <= lon <= right and bottom <= lat <= top for lon, lat in places(row))]
    if args.command == 'near':
        gaps = [min(distance_km(args.near, place) for place in places(row)) for row in rows]
        for row, gap in zip(rows, gaps):
            row['distance_km'] = round(gap, 3)
        rows = [row for row, gap in zip(rows, gaps) if gap <= args.radius]
        rows.sort(key=lambda row: row['distance_km'])
    if getattr(args, 'status', None):
        # Last, so notices left out for an unknown status are only those in the area asked about.
        unknown = [row for row in rows if row['status'] == 'unknown']
        if unknown:
            meta['unknown_status_excluded'] = len(unknown)
            meta['expected_end_passed_excluded'] = sum(end_passed(row) for row in unknown)
        rows = [row for row in rows if row['status'] != 'unknown']
    if args.command == 'rail-closures':
        rows = [row for row in rows if (not args.from_date or row['end'] >= args.from_date) and (not args.to_date or row['start'] <= args.to_date)]
    return rows


def build_parser():
    parser = ArgumentParser(description='NZ utility outages, Auckland rail works and closure calendars')
    sub = parser.add_subparsers(dest='command', required=True)
    sources = sub.add_parser('sources', help='list verified source coverage, access and limits (no network calls)')
    sources.add_argument('--json', action='store_true', help='emit JSON with provenance')
    outages = sub.add_parser('outages', help='fetch an operator outage feed or KiwiRail work notices')
    outages.add_argument('--utility', required=True, choices=[*(key for key in SOURCES if key != 'kiwirail-calendar'), 'power'],
                         help='one operator, or power for every lines company this skill can read')
    outages.add_argument('--area', help='suburb, town or street text to look for in the notices')
    outages.add_argument('--status', choices=('current', 'planned'), help='filter normalised status')
    outages.add_argument('--json', action='store_true', help='emit JSON with provenance')
    add_spatial_arguments(outages)
    rail = sub.add_parser('rail-closures', help='extract closure days from the published KiwiRail PDF calendar')
    rail.add_argument('--from', dest='from_date', type=iso_date, help='inclusive first date, YYYY-MM-DD')
    rail.add_argument('--to', dest='to_date', type=iso_date, help='inclusive last date, YYYY-MM-DD')
    rail.add_argument('--json', action='store_true', help='emit JSON with calendar coverage and provenance')
    nearby = sub.add_parser('near', help='match published point locations within a radius; no geocoding')
    nearby.add_argument('--near', required=True, type=near_point, metavar='lon,lat')
    nearby.add_argument('--radius', type=radius, default=5.0, help='radius in km (default 5)')
    nearby.add_argument('--utility', choices=('watercare', 'wellington', 'all', 'power'), default='watercare', help='default Watercare; all combines Watercare and Wellington; power reads every lines company this skill can')
    nearby.add_argument('--status', choices=('current', 'planned'))
    nearby.add_argument('--json', action='store_true', help='emit JSON with provenance')
    add_spatial_arguments(nearby)
    return parser


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = build_parser()
    as_json = '--json' in argv or '--format=geojson' in argv or ('--format' in argv and 'geojson' in argv)
    meta = source_meta('watercare')
    try:
        args = parser.parse_args(argv)
        if args.command == 'sources':
            meta = provenance(SOURCE_URL, PUBLISHER)
            meta['retrieval_kind'] = 'verified_source_registry'
            rows = [{'utility': key, **value, **source_meta(key), 'verified_on': '2026-12-22' if key in power_feeds.FEEDS else '2026-10-08'} for key, value in SOURCES.items()]
        else:
            utility = 'kiwirail-calendar' if args.command == 'rail-closures' else args.utility
            if utility not in ('all', 'power'):
                meta = source_meta(utility)
            if getattr(args, 'area', None) is not None and not args.area.strip():
                raise InputError('--area must not be blank')
            if args.command == 'rail-closures' and args.from_date and args.to_date and args.from_date > args.to_date:
                raise InputError('--from must be on or before --to')
            if args.command == 'outages' and args.bbox and utility != 'power' and not SOURCES[utility]['spatial'] and SOURCES[utility]['access'] == 'supported':
                raise SourceError(7, f'the {SOURCES[utility]["publisher"]} adapter reads no coordinates; --bbox cannot filter its notices')
            if utility == 'power':
                meta = provenance(SOURCES['wellington']['source_url'], 'NZ lines companies; every record names its own source')
                rows = load_power(meta)
            elif utility == 'all':
                rows = []
                meta = provenance(SOURCE_URL, 'Watercare and Wellington Electricity')
                for key in ('watercare', 'wellington'):
                    # Attribute a possible error to the feed that failed; no partial success.
                    meta = source_meta(key)
                    source_rows, _ = load(key)
                    rows.extend(source_rows)
                meta = provenance(SOURCE_URL, 'Watercare and Wellington Electricity')
            else:
                rows, meta = load(utility)
            rows = filter_rows(rows, args, meta)
            if args.command != 'rail-closures':
                coverage(meta, utility, rows)
        if getattr(args, 'format', 'json') == 'geojson':
            features = [{'type': 'Feature', 'id': row['utility'] + ':' + row['id'], 'geometry': row['geometry'], 'properties': {key: value for key, value in row.items() if key != 'geometry'}} for row in rows]
            payload = geojson_envelope(features, meta)
        else:
            payload = result_envelope(rows, meta)
        if as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False))
        else:
            print(f'{len(rows)} records; {meta["publisher"]}')
            for row in rows:
                if args.command == 'sources':
                    print(f'{row["utility"]}: {row["access"]} — {row["note"]}')
                else:
                    gone = ', '.join(row.get('cancels') or [])
                    print(f'{row["utility"]} {row["id"]}: {row["status"]} {row["kind"]}; {row["start"] or "time unknown"} to {row["end"] or "unknown"}; {row["area"] or "area unknown"}{" (listed, but its expected end has passed)" if row.get("expected_end_passed") else " (by its published time; the operator has not said it started)" if row.get("current_basis") == "published_time" else ""}{"".join(f" ({row[key]})" for key in ("status_note", "start_note") if row.get(key))}{f" (cancels notice {gone}, no longer listed)" if gone else ""}')
            if meta.get('empty_note'):
                print(meta['empty_note'])
            if meta.get('unknown_status_excluded'):
                passed = meta['expected_end_passed_excluded']
                unclear = meta['unknown_status_excluded'] - passed
                if passed:
                    print(f'Left out {passed} notices whose expected end has passed with no word of restoration; they may be running late.')
                if unclear:
                    print(f'Left out {unclear} notices whose status is not known; they may be current.')
            for name, why in (meta.get('networks_failed') or {}).items():
                print(f'Not checked: {name} ({why})')
            for note in [*meta.get('partial_notes', []), *([meta['partial_note']] if meta.get('partial_note') else [])]:
                print(f'Partial: {note}')
            if meta.get('networks_not_covered'):
                print('Not covered here: ' + '; '.join(f'{", ".join(names)} ({why})' for why, names in meta['networks_not_covered'].items()))
            if meta.get('coverage_end'):
                print(f'Calendar coverage: {meta["coverage_start"]} to {meta["coverage_end"]}. {meta["note"]}')
            if meta.get('excluded_unlocated'):
                print(f'Excluded {meta["excluded_unlocated"]} records without published coordinates.')
            print(f'Source: {meta["source_url"]}; retrieved {meta["retrieved_at"]}')
        return 0
    except (InputError, SourceError, ValueError, TypeError, KeyError, OverflowError, zlib.error) as exc:
        code = 2 if isinstance(exc, InputError) else exc.code if isinstance(exc, SourceError) else 6
        message = str(exc) if isinstance(exc, (InputError, SourceError)) else f'source schema failure: {exc}'
        if as_json:
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, 'retry_after', None)), indent=2, allow_nan=False))
        else:
            print(f'nz-utility-outages: {message}', file=sys.stderr)
        return code


if __name__ == '__main__':
    raise SystemExit(main())
