#!/usr/bin/env python3
"""Stream NZ GTFS static tables from bounded, cached public ZIP downloads."""
from __future__ import annotations

import argparse
import csv
import heapq
import hashlib
import http.client
import io
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import zipfile
import zlib
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope, geojson_envelope

TIMEOUT = 10
MAX_DOWNLOAD = 128 * 1024 * 1024
MAX_UNCOMPRESSED = 1024 * 1024 * 1024
NZ = ZoneInfo('Pacific/Auckland')
COPY_WARN_DAYS = 30
DEFAULT_CACHE = Path(os.environ.get('GTFS_NZ_CACHE_DIR') or
                     Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'thecolab-gtfs-nz')
REGISTRY_URL = 'https://gtfs.at.govt.nz/gtfs.zip'
REGISTRY_PUBLISHER = 'NZ public transport agencies'
ALLOWED_DOMAINS = frozenset(('gtfs.at.govt.nz', 'static.opendata.metlink.org.nz',
                            'wrcscheduledata.blob.core.windows.net', 'www.orc.govt.nz',
                            'files.mobilitydatabase.org', 'au-gtfs.remix.com',
                            'data.trilliumtransit.com'))
FEEDS = {
    'at': {
        'name': 'Auckland Transport', 'publisher': 'Auckland Transport',
        'source_url': 'https://gtfs.at.govt.nz/gtfs.zip',
        'licence': 'CC BY 4.0',
    },
    'metlink': {
        'name': 'Metlink (Wellington)', 'publisher': 'Greater Wellington Regional Council',
        'source_url': 'https://static.opendata.metlink.org.nz/v1/gtfs/full.zip',
        'licence': 'Metlink GTFS Terms of Use',
    },
    'busit': {
        'name': 'BUSIT (Waikato)', 'publisher': 'Waikato Regional Council',
        'source_url': 'https://wrcscheduledata.blob.core.windows.net/wrcgtfs/busit-nz-public.zip',
        'licence': None,
    },
    'orbus': {
        'name': 'Orbus (Otago)', 'publisher': 'Otago Regional Council',
        'source_url': 'https://www.orc.govt.nz/transit/google_transit.zip',
        'licence': 'CC BY 4.0',
    },
    'metro': {
        'name': 'Metro (Christchurch and Canterbury)', 'publisher': 'Environment Canterbury (Metro)',
        # The official download needs a key, so this reads a public third-party copy.
        'source_url': 'https://files.mobilitydatabase.org/mdb-1313/latest.zip',
        'licence': 'CC BY 4.0',
        'copy_host': 'Mobility Database',
        'copy_of': 'Metro GTFS Static (official download needs a free key)',
    },
    'baybus': {
        'name': 'Baybus (Bay of Plenty: Tauranga, Rotorua, Whakatāne)',
        'publisher': 'Bay of Plenty Regional Council',
        'source_url': 'https://au-gtfs.remix.com/boprc-nz-public.zip',
        'licence': 'CC BY 4.0',
    },
    'gobay': {
        'name': "goBay (Hawke's Bay: Napier, Hastings)", 'publisher': "Hawke's Bay Regional Council",
        'source_url': 'https://data.trilliumtransit.com/gtfs/hbrc-nz/hbrc-nz.zip',
        'licence': None,
    },
    'taranaki': {
        'name': 'Taranaki buses (New Plymouth, Hāwera)', 'publisher': 'Taranaki Regional Council',
        'source_url': 'https://data.trilliumtransit.com/gtfs/trc-nz/trc-nz.zip',
        'licence': 'CC BY 4.0',
    },
    'ebus': {
        'name': 'eBus (Nelson Tasman)', 'publisher': 'Nelson City Council and Tasman District Council',
        'source_url': 'https://data.trilliumtransit.com/gtfs/nsn-nz/nsn-nz.zip',
        'licence': None,
    },
    'citylink': {
        'name': 'CityLink (Whangārei)', 'publisher': 'Northland Regional Council',
        'source_url': 'https://au-gtfs.remix.com/nrc-nz-public.zip',
        'licence': 'CityLink site terms: free for government and non-commercial use; commercial use needs permission',
    },
}
# Fields consumed by this reader; all upstream columns are preserved on records.
WEEKDAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
# Saved with each cached timetable. Raise it when Feed.problem() checks more, so older copies are downloaded again.
CHECKS = 6
REQUIRED = ('agency.txt', 'stops.txt', 'routes.txt', 'trips.txt', 'stop_times.txt')
FIELDS = {
    'agency.txt': ('agency_name', 'agency_timezone'),
    'stops.txt': ('stop_id', 'stop_name', 'stop_lat', 'stop_lon'),
    'routes.txt': ('route_id', 'route_type'),
    'trips.txt': ('route_id', 'service_id', 'trip_id'),
    'stop_times.txt': ('trip_id', 'stop_id', 'stop_sequence', 'departure_time'),
    'calendar.txt': ('service_id', 'start_date', 'end_date', 'monday', 'tuesday',
                     'wednesday', 'thursday', 'friday', 'saturday', 'sunday'),
    'calendar_dates.txt': ('service_id', 'date', 'exception_type'),
    'feed_info.txt': ('feed_publisher_name', 'feed_publisher_url', 'feed_lang'),
    'shapes.txt': ('shape_id', 'shape_pt_sequence', 'shape_pt_lon', 'shape_pt_lat'),
    'frequencies.txt': ('trip_id', 'start_time', 'end_time', 'headway_secs'),
}


class GTFSFailure(Exception):
    def __init__(self, message, code=6, retry_after=None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


# What a damaged table can raise while it is read.
DAMAGE = (GTFSFailure, ValueError, csv.Error, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError)


class ExpiredFeed(GTFSFailure):
    def __init__(self, message):
        super().__init__(message, 5)


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def gtfs_date(value):
    if not re.fullmatch(r'\d{8}', value):
        raise GTFSFailure(f'Invalid GTFS date: {value!r}')
    try:
        return datetime.strptime(value, '%Y%m%d').date()
    except ValueError as exc:
        raise GTFSFailure(f'Invalid GTFS date: {value!r}') from exc


def check_calendar(name, row, seen):
    """Refuse a row of calendar.txt or calendar_dates.txt that is damaged, or contradicts one already seen."""
    service = row['service_id']
    if not service:
        raise ValueError('service_id is blank')
    if name == 'calendar.txt':
        key, fault = service, f'service {service!r} is repeated'
        if gtfs_date(row['start_date']) > gtfs_date(row['end_date']):
            raise ValueError(f'service {service!r} ends before it starts')
        if any(row[day] not in ('0', '1') for day in WEEKDAYS):
            raise ValueError(f'service {service!r} has a weekday that is not 0 or 1')
    else:
        key, fault = (service, gtfs_date(row['date'])), f"service {service!r} has two entries for {row['date']}"
        if row['exception_type'] not in ('1', '2'):
            raise ValueError('invalid exception_type')
    if key in seen:
        raise ValueError(fault)
    seen.add(key)


def runs_between(row, first, last, removed):
    """Whether a calendar.txt service runs on any day from first to last, given the days calendar_dates.txt takes away."""
    day, end = max(first, gtfs_date(row['start_date'])), min(last, gtfs_date(row['end_date']))
    weekdays = {n for n, name in enumerate(WEEKDAYS) if row[name] == '1'}
    while weekdays and day <= end:  # a week and the days removed at most, unless the range is shorter
        if day.weekday() in weekdays and day not in removed:
            return True
        day += timedelta(days=1)
    return False


def nz_today():
    return datetime.now(NZ).date()


def local_clock(service_day, elapsed):
    """NZ clock time for a GTFS time, which counts from noon minus 12 h (DST safe)."""
    noon = datetime(service_day.year, service_day.month, service_day.day, 12, tzinfo=NZ)
    return (noon.astimezone(timezone.utc) + timedelta(seconds=elapsed - 43200)).astimezone(NZ)


def seconds(value):
    if not re.fullmatch(r'\d{1,3}:\d{2}(?::\d{2})?', value):
        raise ValueError('time must be HH:MM or HH:MM:SS (hours may exceed 24)')
    parts = [int(v) for v in value.split(':')]
    h, m, s = (*parts, 0) if len(parts) == 2 else parts
    if m > 59 or s > 59:
        raise ValueError('minutes and seconds must be between 00 and 59')
    return h * 3600 + m * 60 + s


def coords(lon, lat):
    lon, lat = float(lon), float(lat)
    if not (math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError('coordinates must be finite WGS84 longitude,latitude')
    return lon, lat


def parse_near(value):
    try:
        lon, lat = value.split(',')
        return coords(lon, lat)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('near must be lon,lat in WGS84') from exc


def parse_bbox(value):
    try:
        a, b, c, d = value.split(',')
        lo, la = coords(a, b)
        hi, ha = coords(c, d)
        if lo >= hi or la >= ha:
            raise ValueError('minimum must be smaller than maximum')
        return lo, la, hi, ha
    except ValueError as exc:
        raise argparse.ArgumentTypeError('bbox must be minLon,minLat,maxLon,maxLat with increasing bounds') from exc


def nonnegative(value):
    try:
        v = float(value)
        if not math.isfinite(v) or v < 0:
            raise ValueError()
        return v
    except ValueError as exc:
        raise argparse.ArgumentTypeError('value must be finite and non-negative') from exc


def limit_arg(value):
    try:
        n = int(value)
        if not 1 <= n <= 10000:
            raise ValueError()
        return n
    except ValueError as exc:
        raise argparse.ArgumentTypeError('limit must be between 1 and 10000') from exc


class Feed:
    def __init__(self, path, key, retrieved_at, cached=False, last_modified=None):
        self.key = key
        self.last_modified = last_modified
        self.retrieved_at = retrieved_at
        self.cached = cached
        self._validity = None
        self.not_cached = None
        self.unreadable = None
        self.z = zipfile.ZipFile(path)
        try:
            names = self.z.namelist()
            if len(names) != len(set(names)):
                raise GTFSFailure('GTFS ZIP contains duplicate table names')
            if sum(i.file_size for i in self.z.infolist()) > MAX_UNCOMPRESSED:
                raise GTFSFailure('GTFS ZIP exceeds 1 GiB uncompressed size limit')
            # Only the time zone matters to every command. problem() checks the other tables, so that damage
            # to one stops the commands that need it and no others.
            try:
                self.info = self.read_info()
            except DAMAGE:
                self.info = []
            self.agencies = list(self.rows('agency.txt'))
            zones = {r['agency_timezone'] for r in self.agencies}
            if zones != {'Pacific/Auckland'}:
                raise GTFSFailure(f'Unsupported agency timezone(s): {sorted(zones)}', 7)
        except Exception:
            self.z.close()
            raise

    def close(self):
        self.z.close()

    def read_info(self):
        info = list(self.rows('feed_info.txt', optional=True))
        if len(info) > 10:
            raise GTFSFailure('Unexpected number of feed_info records')
        for row in info:
            for field in ('feed_start_date', 'feed_end_date'):
                if row.get(field):
                    gtfs_date(row[field])
        return info

    def rows(self, name, optional=False):
        if name not in self.z.namelist():
            if optional:
                return
            raise GTFSFailure(f'GTFS ZIP is missing {name}')
        with self.z.open(name) as raw, io.TextIOWrapper(raw, encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream, strict=True)
            if not reader.fieldnames or not set(FIELDS[name]).issubset(reader.fieldnames):
                raise GTFSFailure(f'GTFS table {name} has missing required headers')
            for row in reader:
                if None in row or any(v is None for v in row.values()):
                    raise GTFSFailure(f'Malformed CSV row in {name}, line {reader.line_num}')
                yield row

    def serves_a_day(self, used):
        """Whether any service that a trip uses runs on a day this feed says it covers."""
        first, last = self.validity()
        added, removed = set(), {}
        for row in self.rows('calendar_dates.txt', optional=True):
            if row['service_id'] not in used:
                continue
            day = gtfs_date(row['date'])
            if row['exception_type'] == '1':
                added.add(day)
            else:
                removed.setdefault(row['service_id'], set()).add(day)
        if any(first <= day <= last for day in added):
            return True
        return any(row['service_id'] in used and runs_between(row, first, last, removed.get(row['service_id'], ()))
                   for row in self.rows('calendar.txt', optional=True))

    def problem(self, tables=None):
        """Why these tables, or any, cannot be trusted, or None. Reads every row, so only for a new download."""
        tables = set(FIELDS) if tables is None else tables
        ids = {'stops.txt': set(), 'routes.txt': set(), 'trips.txt': set()}
        parents, services, used_services, used_shapes, calendars, overrides = set(), set(), set(), set(), set(), set()
        times, points, places = {}, {}, {}  # by trip, then by shape

        def known(row, field, table):
            if row[field] not in ids[table]:
                raise ValueError(f'{field} {row[field]!r} is not in {table}')

        def trip_fault(stops):
            """What is wrong with one trip's (sequence, times…) rows, or None."""
            stops.sort()
            if any(a[0] == b[0] for a, b in zip(stops, stops[1:])):
                return 'repeated stop_sequence in trip'
            if len(stops) < 2 or len(stops[0]) < 2 or len(stops[-1]) < 2:
                return 'no start or end time for trip'
            clock = [time for stop in stops for time in stop[1:]]
            return 'times run backwards in trip' if any(a > b for a, b in zip(clock, clock[1:])) else None

        def read(name, row):
            """Every conversion the commands make, and every link they follow. A broken link would drop rows without a word."""
            if name in ids:
                key = row[name[:-5] + '_id']
                if not key or key in ids[name]:
                    raise ValueError(f'{name[:-5]}_id {key!r} is blank or repeated')
                ids[name].add(key)
            if name == 'stops.txt':
                # Only generic nodes (3) and boarding areas (4) may go without a position.
                if row['stop_lon'] or row['stop_lat'] or row.get('location_type') not in ('3', '4'):
                    coords(row['stop_lon'], row['stop_lat'])
                parents.add(row.get('parent_station') or '')
            elif name == 'routes.txt':
                mode(row['route_type'])
            elif name == 'trips.txt':
                known(row, 'route_id', 'routes.txt')
                used_services.add(row['service_id'])
                used_shapes.add(row.get('shape_id') or '')
            elif name == 'stop_times.txt':
                known(row, 'trip_id', 'trips.txt')
                known(row, 'stop_id', 'stops.txt')
                clock = [seconds(row[field]) for field in ('arrival_time', 'departure_time') if row.get(field)]  # blank between timing points
                times.setdefault(row['trip_id'], []).append((int(row['stop_sequence']), *clock))
                if (row.get('pickup_type') or '0') not in ('0', '1', '2', '3'):
                    raise ValueError(f"invalid pickup_type {row['pickup_type']!r}")
            elif name == 'calendar.txt':
                check_calendar(name, row, calendars)
            elif name == 'calendar_dates.txt':
                services.add(row['service_id'])
                check_calendar(name, row, overrides)
            elif name == 'shapes.txt':
                points.setdefault(row['shape_id'], []).append(int(row['shape_pt_sequence']))
                place = coords(row['shape_pt_lon'], row['shape_pt_lat'])
                # None once the shape has been in two places.
                if places.setdefault(row['shape_id'], place) != place:
                    places[row['shape_id']] = None
            elif name == 'frequencies.txt':
                known(row, 'trip_id', 'trips.txt')

        try:
            for name in (name for name in FIELDS if name in tables):  # each table comes after those its rows are checked against
                empty = True
                for row in self.rows(name, optional=name not in REQUIRED):
                    empty = False
                    try:
                        read(name, row)
                    except (GTFSFailure, ValueError) as exc:
                        raise GTFSFailure(f'{name}: {exc}') from exc
                if empty and name in REQUIRED:
                    raise GTFSFailure(f'GTFS table is empty: {name}')
            if 'feed_info.txt' in tables:
                self.read_info()
            if 'calendar.txt' in tables and not {'calendar.txt', 'calendar_dates.txt'}.intersection(self.z.namelist()):
                raise GTFSFailure('GTFS ZIP needs calendar.txt or calendar_dates.txt')
            whole = [('stops.txt', 'parent_station not in the table', parents - {''} - ids['stops.txt']),
                     ('trips.txt', 'service_id not in the calendars', used_services - services - calendars),
                     ('trips.txt', 'no rows in stop_times.txt for trip', ids['trips.txt'] - times.keys()),
                     ('shapes.txt', 'repeated shape_pt_sequence in shape', {key for key, found in points.items() if len(set(found)) < len(found)}),
                     # A feed may leave shapes out, but then its trips must not name any.
                     ('trips.txt', 'fewer than two points in shapes.txt for shape', {key for key in used_shapes - {''} if places.get(key, True) is not None})]
            faults = {}
            for trip, stops in times.items():
                if fault := trip_fault(stops):
                    faults.setdefault(fault, set()).add(trip)
            whole += [('stop_times.txt', fault, trips) for fault, trips in faults.items()]
            needs = {'service_id not in the calendars': 'calendar.txt', 'no rows in stop_times.txt for trip': 'stop_times.txt',
                     'fewer than two points in shapes.txt for shape': 'shapes.txt'}
            for name, fault, found in whole:
                if found and needs.get(fault, name) in tables:
                    raise GTFSFailure(f"{name}: {fault}: {', '.join(map(repr, sorted(found)[:3]))}" + (f' and {len(found) - 3} more' if len(found) > 3 else ''))
            if 'calendar.txt' in tables and not self.serves_a_day(used_services):
                raise GTFSFailure('calendar.txt and calendar_dates.txt: no service with trips runs on any day from {} to {}, the dates this feed covers'
                                  .format(*(day.isoformat() for day in self.validity())))
        except DAMAGE as exc:
            return str(exc)
        return None

    def provenance(self):
        source = FEEDS[self.key]
        meta = provenance(source['source_url'], source['publisher'],
                          licence=source.get('licence'), retrieved_at=self.retrieved_at)
        if self.info:
            meta['feed_info'] = self.info
            starts = [gtfs_date(r['feed_start_date']) for r in self.info if r.get('feed_start_date')]
            ends = [gtfs_date(r['feed_end_date']) for r in self.info if r.get('feed_end_date')]
            if starts and ends:
                meta['latest_data'] = f'{min(starts).isoformat()}/{max(ends).isoformat()}'
            elif starts or ends:
                meta['latest_data'] = (min(starts) if starts else max(ends)).isoformat()
        if self.last_modified:
            meta['source_last_modified'] = self.last_modified
        if source.get('copy_host'):
            meta['copy'] = {'host': source['copy_host'], 'copy_of': source['copy_of'],
                            'copy_date': self.last_modified}
        return meta

    def validity(self):
        """Service dates the feed can answer for: feed_info narrowed by its own calendars."""
        if self._validity is None:
            starts, ends, services, overrides, weekly, removed = [], [], set(), set(), [], {}
            try:
                used = {row['service_id'] for row in self.rows('trips.txt')}
            except DAMAGE:
                used = None  # cannot tell, so every service counts
            # A damaged row could move the dates, so dates() then goes by feed_info instead.
            for row in self.rows('calendar.txt', optional=True):
                check_calendar('calendar.txt', row, services)
                if used is not None and row['service_id'] not in used:
                    continue  # runs nothing, so it says nothing about how long the timetable lasts
                weekly.append(row)
            for row in self.rows('calendar_dates.txt', optional=True):
                check_calendar('calendar_dates.txt', row, overrides)
                if used is not None and row['service_id'] not in used:
                    continue
                if row['exception_type'] == '1':
                    starts.append(gtfs_date(row['date']))
                    ends.append(gtfs_date(row['date']))
                else:
                    removed.setdefault(row['service_id'], set()).add(gtfs_date(row['date']))
            for row in weekly:
                start, end = gtfs_date(row['start_date']), gtfs_date(row['end_date'])
                # With every weekday off, or every day taken away, its dates are only placeholders.
                if runs_between(row, start, end, removed.get(row['service_id'], ())):
                    starts.append(start)
                    ends.append(end)
            if not ends:
                raise GTFSFailure('calendar.txt and calendar_dates.txt: no service with trips runs on any day')
            start, end = min(starts), max(ends)
            stated = [gtfs_date(r['feed_start_date']) for r in self.info if r.get('feed_start_date')]
            if stated:
                start = max(start, min(stated))
            stated = [gtfs_date(r['feed_end_date']) for r in self.info if r.get('feed_end_date')]
            if stated:
                end = min(end, max(stated))
            if start > end:
                raise GTFSFailure(f'feed_info.txt and the calendars share no service dates: they leave {start.isoformat()} to {end.isoformat()}')
            self._validity = start, end
        return self._validity

    def dates(self):
        """validity(), or what feed_info says, or None for each, where the calendars are too damaged to tell."""
        try:
            return self.validity()
        except DAMAGE:
            starts, ends = ([gtfs_date(r[field]) for r in self.info if r.get(field)] for field in ('feed_start_date', 'feed_end_date'))
            return min(starts, default=None), max(ends, default=None)

    def expired(self):
        end = self.dates()[1]
        return end is not None and end < nz_today()

    def expiry(self):
        return (f'expired timetable: {self.key} ended on {self.dates()[1].isoformat()} and '
                'its publisher has not posted a newer one at this URL; no current schedule is available')

    def require_current(self):
        if self.expired():
            raise ExpiredFeed(self.expiry())

    def warnings(self):
        warnings = []
        if not self.info:
            state = 'feed_info.txt cannot be read' if 'feed_info.txt' in self.z.namelist() else 'Source has no feed_info.txt'
            warnings.append(f'{state}; latest_data is not stated.')
        start, end = self.dates()
        if end is None:
            warnings.append('The dates this timetable covers cannot be read, so it may be out of date.')
        if start and start > nz_today():
            warnings.append(f'Timetable starts on {start.isoformat()}; it is not in force yet.')
        if self.not_cached:
            warnings.append(self.not_cached)
        source = FEEDS[self.key]
        if source.get('copy_host'):
            when = f'copy dated {self.last_modified}' if self.last_modified else 'copy date not stated'
            warnings.append(f"This is {source['copy_host']}'s copy of the {source['publisher']} timetable ({when}), "
                            'not a download from the publisher, whose own URL needs a key.')
            if self.last_modified and time.time() - datetime.fromisoformat(
                    self.last_modified.replace('Z', '+00:00')).timestamp() > COPY_WARN_DAYS * 86400:
                warnings.append(f'The copy is more than {COPY_WARN_DAYS} days old; recent timetable changes may be missing.')
        return warnings

    def output(self, records, total, **extra):
        meta = {**self.provenance(), 'feed': self.key, 'cached': self.cached,
                'total': total, 'returned': len(records), 'truncated': total > len(records),
                'warnings': self.warnings(), **extra}
        return result_envelope(records, meta)


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            target = urlsplit(newurl)
            allowed = (target.scheme == 'https' and target.hostname in ALLOWED_DOMAINS and
                       target.port in (None, 443) and target.username is None)
        except ValueError:
            allowed = False
        if not allowed:
            raise GTFSFailure('Redirect target is outside the declared HTTPS host allowlist', 7)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(SafeRedirectHandler())


def error_meta(key=None):
    source = FEEDS.get(key)
    return provenance(source['source_url'] if source else REGISTRY_URL,
                      source['publisher'] if source else REGISTRY_PUBLISHER,
                      licence=source.get('licence') if source else None)


def last_modified(headers):
    """Upstream file date as ISO UTC, or None when missing or unreadable."""
    try:
        value = parsedate_to_datetime(headers['Last-Modified'])
        return value.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')
    except (TypeError, KeyError, ValueError):
        return None


def fingerprint(stream):
    """Hash the opened archive, so a concurrent replacement cannot change its identity."""
    position = stream.tell()
    try:
        stream.seek(0)
        digest = hashlib.sha256()
        size = 0
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
            size += len(block)
        return {'size': size, 'sha256': digest.hexdigest()}
    finally:
        stream.seek(position)


def still_there(path, opened):
    """Whether path is still the file as it was when opened. Hashing takes a while, and it may be replaced or rewritten meanwhile."""
    now = os.lstat(path)
    return all(getattr(now, name) == getattr(opened, name) for name in ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns'))


def cache_is_ours(key, target, sidecar):
    """Whether both cache files may be replaced: neither exists, or the sidecar proves this skill wrote the ZIP."""
    if not any(os.path.lexists(path) for path in (target, sidecar)):
        return True
    try:
        with target.open('rb') as stream:
            opened = os.fstat(stream.fileno())
            identity = fingerprint(stream)
            # Checked after hashing: either file may have been replaced meanwhile.
            meta = json.loads(sidecar.read_text(encoding='utf-8'))
            return (meta['source_url'] == FEEDS[key]['source_url'] and
                    all(meta[k] == v for k, v in identity.items()) and still_there(target, opened))
    except (OSError, ValueError, TypeError, KeyError):
        return False


def get_feed(key, cache_dir=DEFAULT_CACHE, max_age=86400, refresh=False):
    directory = Path(cache_dir)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (key + '.zip')
    sidecar = directory / (key + '.json')
    if not refresh and target.is_file() and sidecar.is_file():
        cached = None
        try:
            meta = json.loads(sidecar.read_text(encoding='utf-8'))
            fetched = datetime.fromisoformat(meta['retrieved_at'].replace('Z', '+00:00')).timestamp()
            if meta['source_url'] == FEEDS[key]['source_url'] and meta.get('checks') == CHECKS and 0 <= time.time() - fetched < max_age:
                cached = Feed(target, key, meta['retrieved_at'], cached=True,
                              last_modified=meta.get('last_modified'))
                identity = fingerprint(cached.z.fp)
                # An expired timetable is re-requested in case a new one is out.
                if all(meta.get(k) == v for k, v in identity.items()) and cached.validity()[1] >= nz_today():
                    return cached
        except (ValueError, TypeError, KeyError, GTFSFailure, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, csv.Error):
            pass  # Invalid or obsolete caches are downloaded again, never served silently.
        if cached is not None:
            cached.close()
    temporary = metadata_temp = None
    candidate = None
    try:
        # Cache creation/writes sit outside the network OSError classification.
        with tempfile.NamedTemporaryFile(dir=directory, suffix='.zip', delete=False) as destination:
            temporary = Path(destination.name)
            request = urllib.request.Request(FEEDS[key]['source_url'], headers={
                'User-Agent': 'TheColab-gtfs-nz/1.0', 'Accept': 'application/zip'})
            deadline = time.monotonic() + 50
            try:
                with OPENER.open(request, timeout=TIMEOUT) as response:
                    retrieved_at = utc_now()
                    modified = last_modified(getattr(response, 'headers', None))
                    size = 0
                    # Return after one buffered/socket read so a dripping response
                    # still lets the loop check the download deadline.
                    read_block = getattr(response, 'read1', response.read)
                    while True:
                        if time.monotonic() >= deadline:
                            raise GTFSFailure('network error: download exceeded 50 s', 5)
                        block = read_block(1024 * 1024)
                        if time.monotonic() >= deadline:
                            raise GTFSFailure('network error: download exceeded 50 s', 5)
                        if not block:
                            break
                        size += len(block)
                        if size > MAX_DOWNLOAD:
                            raise GTFSFailure('Download exceeds 128 MiB size limit')
                        try:
                            destination.write(block)
                        except OSError as exc:
                            raise GTFSFailure('Could not write GTFS cache; check cache permissions', 6) from exc
            except urllib.error.HTTPError as exc:
                # Any other 4xx, except the temporary 408 and 425, means the feed has moved. That is not an outage.
                code = 4 if exc.code in (401, 403, 406, 429, 451) else 5 if exc.code >= 500 or exc.code in (408, 425) else 6
                raise GTFSFailure(f'{"feed has moved or changed" if code == 6 else "network error"}: HTTP {exc.code} downloading {key}', code,
                                  exc.headers.get('Retry-After')) from exc
            except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
                # Never echo exception URLs: a transport might contain proxy credentials.
                raise GTFSFailure(f'network error: could not download {key} (10 s socket timeout)', 5) from exc
        try:
            candidate = Feed(temporary, key, retrieved_at, last_modified=modified)
        except (UnicodeError, csv.Error) as exc:
            raise GTFSFailure('Could not parse GTFS tables; expected UTF-8 CSV', 6) from exc
        identity = fingerprint(candidate.z.fp)
        problem = candidate.unreadable = candidate.problem()
        if problem:
            candidate.not_cached = f'The download was not cached, because part of it cannot be read: {problem}'
        elif not cache_is_ours(key, target, sidecar):
            candidate.not_cached = (f'The download was not cached: {target} or {sidecar.name} was not written by this skill, '
                                    'or changed since. Move it, or use another --cache-dir.')
        if candidate.not_cached:
            # Answer from the open download, which is then removed, and leave the existing files alone.
            result = candidate
            candidate = None
            return result
        os.replace(temporary, target)
        temporary = None
        # Keep this opened ZIP paired with its own provenance during concurrent downloads.
        candidate.z.filename = str(target)
        with tempfile.NamedTemporaryFile(dir=directory, mode='w', encoding='utf-8', delete=False) as f:
            metadata_temp = Path(f.name)
            json.dump({'source_url': FEEDS[key]['source_url'], 'retrieved_at': retrieved_at,
                       'last_modified': modified, 'checks': CHECKS, **identity}, f)
        os.replace(metadata_temp, sidecar)
        metadata_temp = None
        result = candidate
        candidate = None
        return result
    finally:
        if candidate is not None:
            candidate.close()
        for path in (temporary, metadata_temp):
            if path is not None:
                try:
                    path.unlink(missing_ok=True)
                except PermissionError:  # Windows cannot remove the ZIP while it is open.
                    pass


# The tables each command's answer rests on. Each set holds every table its rows are checked against.
RESTS_ON = {
    'stops': {'stops.txt'},
    'routes': {'routes.txt'},
    'trips': {'routes.txt', 'trips.txt'},
    'departures': set(FIELDS) - {'shapes.txt'},
    'shapes': {'routes.txt', 'trips.txt', 'shapes.txt'},
}


def require_sound(feed, command):
    """Refuse an answer from tables that failed the checks. A copy that was saved has passed them all."""
    fault = feed.unreadable and feed.problem(RESTS_ON[command])
    if fault:
        raise GTFSFailure(f'The publisher\'s current download is damaged, so {command} cannot be trusted from it: {fault}')


def weekly_services(feed, day):
    """Services calendar.txt runs on this day, before any exception for the date."""
    weekday = WEEKDAYS[day.weekday()]
    return {row['service_id'] for row in feed.rows('calendar.txt', optional=True)
            if gtfs_date(row['start_date']) <= day <= gtfs_date(row['end_date']) and row[weekday] == '1'}


def active_services(feed, day):
    value = day.strftime('%Y%m%d')
    active = weekly_services(feed, day)
    for row in feed.rows('calendar_dates.txt', optional=True):
        if row['date'] == value:
            if row['exception_type'] == '1':
                active.add(row['service_id'])
            elif row['exception_type'] == '2':
                active.discard(row['service_id'])
            else:
                raise GTFSFailure('calendar_dates.txt has an invalid exception_type')
    return active


def route_rows(feed, selector=None):
    rows = list(feed.rows('routes.txt'))
    if selector is None:
        return rows
    exact = [r for r in rows if r['route_id'] == selector]
    matches = exact or [r for r in rows if r.get('route_short_name') == selector]
    if not matches:
        raise GTFSFailure(f'Unknown route {selector!r}; use routes to find a route_id', 2)
    if len(matches) > 1:
        ids = ', '.join(r['route_id'] for r in matches)
        raise GTFSFailure(f'Ambiguous route short name {selector!r}; choose route_id: {ids}', 2)
    return matches


def mode(route_type):
    n = int(route_type)
    if n == 3 or 700 <= n <= 799 or 200 <= n <= 299 or n == 11 or 800 <= n <= 899:
        return 'bus'
    if n in (1, 2, 12) or 100 <= n <= 199 or 300 <= n <= 499:
        return 'rail'
    if n == 4 or 1000 <= n <= 1099 or 1200 <= n <= 1299:
        return 'ferry'
    if n == 0 or 900 <= n <= 999:
        return 'tram'
    if n in (5, 6, 7) or 1300 <= n <= 1499:
        return 'cable'
    return 'other'


def in_bbox(point, bbox):
    return bbox is None or (bbox[0] <= point[0] <= bbox[2] and bbox[1] <= point[1] <= bbox[3])


def distance(a, b):
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    q = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371008.8 * 2 * math.asin(math.sqrt(min(1, q)))


def bounded(rows, limit, order=None):
    """Keep at most limit records while counting all matching rows."""
    kept, total = [], 0
    for row in rows:
        total += 1
        if order is None:
            if len(kept) < limit:
                kept.append(row)
        else:
            item = (-order(row), -total, row)
            if len(kept) < limit:
                heapq.heappush(kept, item)
            elif item[:2] > kept[0][:2]:
                heapq.heapreplace(kept, item)
    if order is not None:
        kept = [v[2] for v in sorted(kept, key=lambda v: (-v[0], -v[1]))]
    return kept, total


def stops(feed, args):
    def matching():
        for row in feed.rows('stops.txt'):
            # Coordinate-less entrances/stations are legal; retain them in non-spatial JSON.
            if row['stop_lon'] and row['stop_lat']:
                point = coords(row['stop_lon'], row['stop_lat'])
                row['stop_lon'], row['stop_lat'] = point
                if not in_bbox(point, args.bbox):
                    continue
                if args.near:
                    metres = distance(args.near, point)
                    if metres > args.radius:
                        continue
                    row['distance_m'] = round(metres, 2)
            elif args.bbox or args.near or args.format == 'geojson':
                continue
            yield row
    records, total = bounded(matching(), args.limit, (lambda r: r['distance_m']) if args.near else None)
    out = feed.output(records, total)
    if args.format == 'geojson':
        out = feature_collection(out, [feature(r, 'Point', [r['stop_lon'], r['stop_lat']]) for r in out['results']])
    return out


def routes(feed, args):
    rows = ({**r, 'mode': mode(r['route_type'])} for r in route_rows(feed))
    records, total = bounded((r for r in rows if not args.type or r['mode'] == args.type), args.limit)
    return feed.output(records, total)


def trips(feed, args):
    route = route_rows(feed, args.route)[0]
    records, total = bounded((r for r in feed.rows('trips.txt') if r['route_id'] == route['route_id']), args.limit)
    return feed.output(records, total, route_id=route['route_id'])


def between(timed, sequence):
    """The earliest and latest time (None if unknown) for a stop with no departure time, from a trip's timed stops around it."""
    # After it leaves the timed stop before, and before it arrives at the next one, where it may wait.
    low = max((leaves for at, _, leaves in timed if at <= sequence), default=0)
    high = min((arrives for at, arrives, _ in timed if at > sequence), default=None)
    if high is None:  # the last stop, where only the arrival is published
        high = next((arrives for at, arrives, _ in timed if at == sequence), None)
    return low, high


def untimed_pickups(feed, blanks, trip_index, active, day, from_instant, threshold, calendar_day):
    """Count pick-ups with no published time: (in this answer's window, only possibly on this calendar day).

    A blank time lies between the trip's timed stops on either side. That is enough to tell whether a trip of
    a neighbouring service date can be here on this calendar day, without inventing a time.
    """
    if not blanks:
        return 0, 0
    timed = {trip_id: [] for trip_id, _ in blanks}
    for row in feed.rows('stop_times.txt'):
        if row['trip_id'] in timed and (row['departure_time'] or row.get('arrival_time')):
            arrives, leaves = row.get('arrival_time') or row['departure_time'], row['departure_time'] or row['arrival_time']
            timed[row['trip_id']].append((int(row['stop_sequence']), seconds(arrives), seconds(leaves)))
    here = other = 0
    for trip_id, sequence in blanks:
        low, high = between(timed[trip_id], sequence)
        for service_day, ids in active.items():
            if trip_index[trip_id]['service_id'] not in ids:
                continue
            latest = None if high is None else local_clock(service_day, high)
            possible = local_clock(service_day, low).date() <= day and (
                latest is None or latest.date() >= day and latest.timestamp() >= from_instant)
            if possible if calendar_day else service_day == day and (high is None or high >= threshold):
                here += 1
            elif possible and service_day != day and not calendar_day:
                other += 1
    return here, other


def frequency_pickups(feed, stops, timed, trip_index, active, day, from_instant, threshold, calendar_day):
    """Whether a trip that runs "every N minutes" can leave this stop: (in this answer's window, otherwise on this calendar day).

    The starts of the trip, plus how long it takes to get here, are enough to tell.
    """
    here = other = False
    windows = {}
    for row in feed.rows('frequencies.txt', optional=True):
        start, end = seconds(row['start_time']), seconds(row['end_time'])
        headway = int(row['headway_secs']) if row['headway_secs'].isdecimal() else 0
        if row.get('exact_times') == '1' and headway:
            starts = [(at, at) for at in range(start, end, headway)]
        else:  # Any time from the start until just before the end, which is not itself a start.
            starts = [(start, max(start, end - 1))]
        windows.setdefault(row['trip_id'], []).extend(starts)
    for trip_id, sequence, at in stops:
        first = min((leaves for _, _, leaves in timed[trip_id]), default=0)
        soonest, longest = (at, at) if at is not None else between(timed[trip_id], sequence)
        if longest is None:
            longest = soonest
        for start, end in windows[trip_id]:
            opens, closes = start + soonest - first, end + longest - first
            for service_day, ids in active.items():
                if trip_index[trip_id]['service_id'] not in ids:
                    continue
                latest = local_clock(service_day, closes)
                possible = local_clock(service_day, opens).date() <= day <= latest.date() and latest.timestamp() >= from_instant
                if possible if calendar_day else service_day == day and closes >= threshold:
                    here = True
                elif possible and service_day != day:
                    other = True
    return here, other


def departures(feed, args):
    day = date.fromisoformat(args.date) if args.date else nz_today()
    threshold = seconds(args.time)
    all_stops = list(feed.rows('stops.txt'))
    matches = [s for s in all_stops if s['stop_id'] == args.stop]
    matches = matches or [s for s in all_stops if s.get('stop_code') == args.stop]
    if not matches:
        raise GTFSFailure(f'Unknown stop {args.stop!r}; use stops to find a stop_id', 2)
    if len(matches) > 1:
        raise GTFSFailure('Ambiguous stop code; supply an exact stop_id', 2)
    stop = matches[0]
    included = {stop['stop_id']}
    included.update(s['stop_id'] for s in all_stops if s.get('parent_station') == stop['stop_id'])
    start, end = feed.validity()
    if not start <= day <= end:
        raise GTFSFailure(f'Service date {day.isoformat()} is outside this timetable, which covers '
                          f'{start.isoformat()} to {end.isoformat()}; its services are unknown', 2)
    previous = day - timedelta(days=1)
    has_previous = previous >= start
    active = {day: active_services(feed, day), previous: active_services(feed, previous) if has_previous else set()}
    # When daylight saving starts, noon minus 12 h is 23:00 the night before, so the
    # following service date's first hour of trips leaves on this calendar day.
    following = day + timedelta(days=1)
    reaches_back = local_clock(following, 0).date() == day
    if reaches_back:
        active[following] = active_services(feed, following) if following <= end else set()
    # The first time the clock shows the threshold. When daylight saving ends, 02:00 to 03:00 happens
    # twice, and a trip in the second pass is later even though its clock reading can be earlier.
    # When it starts, the clock goes from 02:00 to 03:00, so a time in between means 03:00.
    starts = datetime(day.year, day.month, day.day, tzinfo=NZ) + timedelta(seconds=threshold)
    if starts.astimezone(timezone.utc).astimezone(NZ).replace(tzinfo=None) != starts.replace(tzinfo=None):
        starts = starts.replace(hour=3, minute=0, second=0)
    from_instant = starts.timestamp()
    calendar_day = args.calendar_day
    route_index = {r['route_id']: r for r in route_rows(feed)}
    trip_index = {r['trip_id']: {k: r.get(k, '') for k in
                  ('trip_id', 'route_id', 'service_id', 'trip_headsign', 'direction_id')}
                  for r in feed.rows('trips.txt') if r['service_id'] in set().union(*active.values())}
    # A calendar can hold services that no trip uses. Those run nothing.
    services = active[day] & {trip['service_id'] for trip in trip_index.values()}
    frequency_ids = {r['trip_id'] for r in feed.rows('frequencies.txt', optional=True)}
    last_sequence, blanks, by_frequency, frequency_times = {}, [], [], {}
    for row in feed.rows('stop_times.txt'):
        if row['trip_id'] not in trip_index:
            continue
        sequence = int(row['stop_sequence'])
        last_sequence[row['trip_id']] = max(sequence, last_sequence.get(row['trip_id'], sequence))
        if row['trip_id'] in frequency_ids:
            arrives, leaves = row.get('arrival_time') or row['departure_time'], row['departure_time'] or row.get('arrival_time')
            frequency_times.setdefault(row['trip_id'], []).extend([(sequence, seconds(arrives), seconds(leaves))] if arrives else [])
            if row['stop_id'] in included and row.get('pickup_type') != '1':
                by_frequency.append((row['trip_id'], sequence, seconds(row['departure_time']) if row['departure_time'] else None))
            continue
        if row['stop_id'] in included and not row['departure_time'] and row.get('pickup_type') != '1':
            blanks.append((row['trip_id'], sequence))
    frequent, frequent_other = frequency_pickups(feed, by_frequency, frequency_times, trip_index, active, day, from_instant, threshold, args.calendar_day)
    if frequent:
        raise GTFSFailure('Frequency-based departures at this stop are unsupported', 7)
    untimed, untimed_other = untimed_pickups(feed, blanks, trip_index, active, day, from_instant, threshold, args.calendar_day)
    after_midnight = night_before = 0

    def matching():
        nonlocal after_midnight, night_before
        for row in feed.rows('stop_times.txt'):
            if row['stop_id'] not in included or row['trip_id'] not in trip_index or row['trip_id'] in frequency_ids:
                continue
            if row.get('pickup_type') == '1':
                continue  # No passenger boarding at this stop.
            trip = trip_index[row['trip_id']]
            if not row['departure_time']:
                continue  # No invented interpolation for intermediate stops.
            when = seconds(row['departure_time'])
            route = route_index.get(trip['route_id'])
            if route is None:
                raise GTFSFailure('Trip refers to an unknown route_id')
            for service_day, ids in active.items():
                if trip['service_id'] not in ids:
                    continue
                local = local_clock(service_day, when)
                in_calendar_day = local.date() == day and local.timestamp() >= from_instant
                if service_day == previous and in_calendar_day and not calendar_day:
                    after_midnight += 1
                if service_day == following and in_calendar_day and not calendar_day:
                    night_before += 1
                if not (in_calendar_day if calendar_day else service_day == day and when >= threshold):
                    continue
                yield {**row, **trip, 'route_short_name': route.get('route_short_name', ''),
                       'route_type': route['route_type'], 'scheduled_seconds': when,
                       'service_date': service_day.isoformat(), 'timezone': 'Pacific/Auckland',
                       'local_departure': local.isoformat(timespec='seconds'),
                       'scheduled': True, 'terminates': int(row['stop_sequence']) == last_sequence[row['trip_id']]}
    records, total = bounded(matching(), args.limit,
                             lambda r: datetime.fromisoformat(r['local_departure']).timestamp())
    # Only exceptions that change what runs: an unused service, or one not due that day, explains nothing.
    used, weekly = {r['service_id'] for r in feed.rows('trips.txt')}, weekly_services(feed, day)
    added, removed = len(services - weekly), len((weekly & used) - services)
    out = feed.output(records, total, service_date=day.isoformat(), time=args.time,
                      date_mode='calendar_day' if calendar_day else 'service_date',
                      stop=stop, included_stop_ids=sorted(included),
                      active_service_count=len(services), untimed_stop_times=untimed,
                      calendar_exceptions={'added': added, 'removed': removed})
    warnings = out['meta']['warnings']
    if not services:
        warnings.append(f'The timetable has no services at all on service date {day.isoformat()}'
                        + (' (removed by calendar exceptions, as on a public holiday).' if removed else '.'))
    elif not total and untimed:
        warnings.append('Services run on this date, but none has a published departure time at this stop from the requested time.')
    elif not total:
        warnings.append('Services run on this date, but none is scheduled to pick up at this stop from the requested time.')
    if after_midnight:
        warnings.append(f'{after_midnight} departure(s) in the early hours of {day.isoformat()} belong to the previous '
                        'service date and are not listed; add --calendar-day to include them.')
    if night_before:
        warnings.append(f'{night_before} departure(s) late on {day.isoformat()} belong to the following service date, because '
                        'daylight saving starts overnight, and are not listed; add --calendar-day to include them.')
    if reaches_back and following > end:
        warnings.append(f'Trips of service date {following.isoformat()} that leave after 23:00 on {day.isoformat()}, because '
                        f'daylight saving starts overnight, are unknown: this timetable ends on {end.isoformat()}.')
    if not has_previous and (calendar_day or threshold < 6 * 3600):
        warnings.append(f'After-midnight trips from {previous.isoformat()} are unknown: this timetable starts on {start.isoformat()}.')
    if frequency_ids:
        out['meta']['warnings'].append('Feed has frequency-based trips, but none can pick up here in the time asked for; no frequency expansion applied.')
    if frequent_other:
        out['meta']['warnings'].append(f'Frequency-based trips of a neighbouring service date may leave this stop on {day.isoformat()}; they are not listed.')
    if untimed:
        out['meta']['warnings'].append(f'{untimed} stop_times have no departure_time; no interpolation applied. '
                                       'Those trips may pick up here but are not listed.')
    if untimed_other:
        out['meta']['warnings'].append(f'{untimed_other} stop_times of a neighbouring service date have no departure_time and may fall on '
                                       f'{day.isoformat()}; they are not listed. Add --calendar-day to count them for that date.')
    return out


def intersects(points, bbox):
    if bbox is None or any(in_bbox(p, bbox) for p in points):
        return True
    # Liang-Barsky segment clipping tests; return full geometry when it intersects.
    for a, b in zip(points, points[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        lower, upper = 0.0, 1.0
        for p, q in zip((-dx, dx, -dy, dy), (a[0]-bbox[0], bbox[2]-a[0], a[1]-bbox[1], bbox[3]-a[1])):
            if p == 0:
                if q < 0:
                    break
            elif p < 0:
                lower = max(lower, q / p)
            else:
                upper = min(upper, q / p)
            if lower > upper:
                break
        else:
            return True
    return False


def feature(record, kind, coordinates):
    return {'type': 'Feature', 'properties': record,
            'geometry': {'type': kind, 'coordinates': coordinates}}


def feature_collection(out, features):
    return geojson_envelope(features, out['meta'])


def shapes(feed, args):
    route = route_rows(feed, args.route)[0]
    ids = {r['shape_id'] for r in feed.rows('trips.txt')
           if r['route_id'] == route['route_id'] and r.get('shape_id')}
    if not ids or 'shapes.txt' not in feed.z.namelist():
        raise GTFSFailure('This route has no published shapes', 7)
    # Route-only geometry is held; never build an index of all feed shapes.
    points = {key: [] for key in ids}
    for r in feed.rows('shapes.txt'):
        if r['shape_id'] in ids:
            point = coords(r['shape_pt_lon'], r['shape_pt_lat'])
            points[r['shape_id']].append((int(r['shape_pt_sequence']), point))
    features = []
    total = 0
    for key in sorted(ids):
        line = [list(p) for _, p in sorted(points[key])]
        if len(line) < 2:
            raise GTFSFailure(f'Shape {key!r} has fewer than two points')
        if not intersects(line, args.bbox):
            continue
        total += 1
        if len(features) < args.limit:
            features.append(feature({'shape_id': key, 'route_id': route['route_id']}, 'LineString', line))
    out = feed.output([], total, route_id=route['route_id'])
    out['meta'].update(returned=len(features), truncated=total > len(features))
    return feature_collection(out, features)


def feed_status(args):
    records = []
    for key in ([args.feed] if args.feed else FEEDS):
        meta = {'feed': key, 'name': FEEDS[key]['name'], **error_meta(key)}
        try:
            feed = get_feed(key, args.cache_dir, args.max_age, refresh=args.refresh)
            try:
                meta.update(feed.provenance())
                if feed.unreadable and feed.expired():
                    raise ExpiredFeed(f'{feed.expiry()}. Part of it also cannot be read: {feed.unreadable}')
                feed.require_current()
                if feed.unreadable:
                    raise GTFSFailure(f'Part of this feed cannot be read: {feed.unreadable}. Commands that need that part refuse to answer; others still work')
                meta.update(status='available', cached=feed.cached,
                            zip_bytes=os.fstat(feed.z.fp.fileno()).st_size,
                            tables=feed.z.namelist(), warnings=feed.warnings())
            finally:
                feed.close()
        except (GTFSFailure, zipfile.BadZipFile, zlib.error, RuntimeError, UnicodeError, csv.Error, ValueError, OSError, EOFError) as exc:
            code = exc.code if isinstance(exc, GTFSFailure) else 6
            message = str(exc) if isinstance(exc, GTFSFailure) else 'Invalid GTFS archive or cache'
            meta.update(status='expired' if isinstance(exc, ExpiredFeed) else 'blocked' if code == 4 else 'unavailable' if code == 5 else 'invalid',
                        error=error_envelope(code, message, {},
                              retry_after=exc.retry_after if isinstance(exc, GTFSFailure) else None)['error'])
        records.append(meta)
    failures = [r for r in records if r['status'] != 'available']
    if len(failures) == len(records):
        codes = [r['error']['code'] for r in failures]
        code = codes[0] if len(codes) == 1 else 4 if 4 in codes else 5 if all(c == 5 for c in codes) else 6
        message = '; '.join(f"{r['feed']} (code {r['error']['code']}): {r['error']['message']}" for r in failures)
        retry_after = next((r['error']['retry_after'] for r in failures if 'retry_after' in r['error']), None)
        raise GTFSFailure(message, code, retry_after)
    meta = {**provenance(REGISTRY_URL, REGISTRY_PUBLISHER), 'total': len(records),
            'returned': len(records), 'truncated': False,
            'warnings': [f"{r['feed']}: {r['status']} ({r['error']['message']})" for r in failures]}
    return result_envelope(records, meta)


class JSONArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        argv = getattr(self, 'input_argv', sys.argv[1:])
        machine = '--json' in argv or 'shapes' in argv or '--format=geojson' in argv or any(
            a == '--format' and i + 1 < len(argv) and argv[i + 1] == 'geojson' for i, a in enumerate(argv))
        if machine:
            key = next((a.split('=', 1)[1] for a in argv if a.startswith('--feed=')), None)
            if '--feed' in argv and argv.index('--feed') + 1 < len(argv):
                key = argv[argv.index('--feed') + 1]
            print(json.dumps(error_envelope(2, message, error_meta(key)), ensure_ascii=False))
            self.exit(2)
        super().error(message)


def parser(argv=None):
    p = JSONArgumentParser(description=__doc__)
    p.input_argv = list(argv) if argv is not None else sys.argv[1:]
    sub = p.add_subparsers(dest='command', required=True)
    for name, help_text in (
        ('feeds', 'list verified feed registry and live ZIP/feed_info status'),
        ('stops', 'list or spatially filter stops'), ('routes', 'list routes by transport type'),
        ('trips', 'list trips for a route'), ('departures', 'scheduled departures on a GTFS service date'),
        ('shapes', 'route shape LineStrings as GeoJSON')):
        s = sub.add_parser(name, help=help_text)
        s.input_argv = p.input_argv
        s.add_argument('--json', action='store_true', help='emit machine-readable JSON')
        s.add_argument('--feed', choices=FEEDS, required=name != 'feeds', help='registered feed identifier')
        s.add_argument('--cache-dir', type=Path, default=DEFAULT_CACHE, help='ZIP cache directory')
        s.add_argument('--max-age', type=nonnegative, default=86400, metavar='SECONDS', help='cache maximum age (default 86400 seconds)')
        s.add_argument('--refresh', action='store_true', help='download a fresh ZIP')
        if name != 'feeds':
            s.add_argument('--limit', type=limit_arg, default=100, help='maximum records or shapes (default 100)')
        if name in ('stops', 'shapes'):
            s.add_argument('--bbox', type=parse_bbox, help='minLon,minLat,maxLon,maxLat')
            s.add_argument('--format', choices=('json', 'geojson') if name == 'stops' else ('geojson',),
                           default='json' if name == 'stops' else 'geojson')
        if name == 'stops':
            s.add_argument('--near', type=parse_near, help='lon,lat in WGS84')
            s.add_argument('--radius', type=nonnegative, default=500, metavar='METRES')
        if name == 'routes':
            s.add_argument('--type', choices=('bus', 'rail', 'ferry', 'tram', 'cable', 'other'))
        if name in ('trips', 'shapes'):
            s.add_argument('--route', required=True, help='exact route_id or unambiguous route_short_name')
        if name == 'departures':
            s.add_argument('--stop', required=True, help='exact stop_id or unambiguous stop_code; stations include child stops')
            s.add_argument('--date', help='GTFS service date YYYY-MM-DD (default today in NZ)')
            s.add_argument('--time', default='00:00', help='inclusive minimum GTFS time HH:MM[:SS]; supports 24+ hours')
            s.add_argument('--calendar-day', action='store_true',
                           help="treat --date as a clock day, midnight to midnight, including trips that belong to the service date before or after")
    return p


def human(out):
    if out.get('type') == 'FeatureCollection':
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    meta = out['meta']
    print(f"Returned {meta['returned']} of {meta['total']} records")
    for row in out['results']:
        if 'status' in row:
            print(f"{row['feed']}: {row['name']} — {row['status']}; {json.dumps(row.get('latest_data', {}))}")
            for warning in row.get('warnings', []):
                print('  Warning: ' + warning)
        elif 'departure_time' in row:
            terminal = ' (terminal arrival)' if row['terminates'] else ''
            condition = {'2': ' (only if you phone the operator first)', '3': ' (only if you arrange it with the driver)'}.get(row.get('pickup_type'), '')
            print(f"{row['local_departure'][:16].replace('T', ' ')}  ({row['departure_time']})  {row['route_short_name']}  {row['trip_headsign']}  stop={row['stop_id']}{terminal}{condition}")
        elif 'stop_name' in row:
            print(f"{row['stop_id']}  {row['stop_name']}  {row['stop_lon']},{row['stop_lat']}")
        elif 'route_type' in row:
            print(f"{row['route_id']}  {row.get('route_short_name', '')}  {row.get('route_long_name', '')}  {row['mode']}")
        else:
            print(f"{row['trip_id']}  {row['service_id']}  {row.get('trip_headsign', '')}")
    print('Source: ' + str(meta['source_url']))
    for warning in meta.get('warnings', []):
        print('Warning: ' + warning)


def main(argv=None):
    args = parser(argv).parse_args(argv)
    machine = args.json or getattr(args, 'format', None) == 'geojson'
    feed = None
    try:
        # Reject invalid dates/times before a network request.
        if args.command == 'departures':
            try:
                if args.date:
                    date.fromisoformat(args.date)
                if seconds(args.time) >= 86400 and args.calendar_day:
                    raise ValueError('--calendar-day needs a clock time before 24:00')
            except ValueError as exc:
                raise GTFSFailure('Invalid service date or time: ' + str(exc), 2) from exc
        if args.command == 'feeds':
            out = feed_status(args)
        else:
            feed = get_feed(args.feed, args.cache_dir, args.max_age, args.refresh)
            feed.require_current()
            require_sound(feed, args.command)
            out = {'stops': stops, 'routes': routes, 'trips': trips,
                   'departures': departures, 'shapes': shapes}[args.command](feed, args)
        if machine:
            print(json.dumps(out, indent=2, ensure_ascii=False, allow_nan=False))
        else:
            human(out)
        return 0
    except (GTFSFailure, zipfile.BadZipFile, zlib.error, RuntimeError, UnicodeError, csv.Error, ValueError, OSError, EOFError) as exc:
        if isinstance(exc, GTFSFailure):
            code, message = exc.code, str(exc)
        else:
            code, message = 6, 'Could not parse GTFS archive or access cache; check source tables and cache permissions'
        meta = error_meta(args.feed)
        error = error_envelope(code, message, meta,
                               retry_after=exc.retry_after if isinstance(exc, GTFSFailure) else None)
        if machine:
            print(json.dumps(error, ensure_ascii=False))
        else:
            print('Error: ' + message, file=sys.stderr)
        return code
    finally:
        if feed is not None:
            feed.close()


if __name__ == '__main__':
    raise SystemExit(main())
