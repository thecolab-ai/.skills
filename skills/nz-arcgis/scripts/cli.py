#!/usr/bin/env python3
"""Keyless, read-only ArcGIS REST client with exact publisher route restrictions."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import http.client
import io
import json
import math
from pathlib import Path
import re
import sys
import time
import unicodedata
import field_policy
from provenance import provenance as make_provenance, result_envelope, geojson_envelope, error_envelope, ERROR_TYPES
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = json.loads((ROOT / 'references/orgs.json').read_text())
CURATED = json.loads((ROOT / 'references/layers-auckland.json').read_text()) if (ROOT / 'references/layers-auckland.json').exists() else []
CATALOGUE = CURATED if isinstance(CURATED, dict) else {'layers': CURATED}
CURATED = CATALOGUE['layers']
NZ_CATALOGUE = json.loads((ROOT / 'references/layers-nz.json').read_text()) if (ROOT / 'references/layers-nz.json').exists() else {'layers': []}
NZ_CURATED = NZ_CATALOGUE['layers']
REVIEWED = json.loads((ROOT / 'references/reviewed-layers.json').read_text())
PRESETS = json.loads((ROOT / 'references/presets.json').read_text())
VERIFICATION = json.loads((ROOT / 'references/verification.json').read_text())
PUBLISHERS = 'New Zealand public-sector and utility ArcGIS publishers'
REPO_URL = 'https://github.com/thecolab-ai/.skills/blob/main/skills/nz-arcgis/references/'
TAGS = {'F1': 'flooding/flow paths', 'T1': 'congestion', 'T2': 'near-miss safety', 'T3': 'incidents/roadworks', 'W1': 'construction and demolition materials', 'W2': 'reuse/repair/recycling', 'W3': 'illegal dumping'}
ACTIVE_BUDGET = None
SERVER_TYPES = {'FeatureServer', 'MapServer', 'ImageServer'}
ROBOTS_DISALLOWED_HOSTS = frozenset({'tiledimageservices1.arcgis.com'})
FIELD = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$')
UNKNOWN_LICENCE = re.compile(r'not stated|^not specified\b|does not state|no .*licen[cs]e', re.I)


def reject_non_finite(constant):
    raise ValueError(f'non-finite JSON constant: {constant}')


def check_robots_allowed(url):
    host = (urllib.parse.urlsplit(url).hostname or '').lower()
    if host in ROBOTS_DISALLOWED_HOSTS:
        raise ClientError(f'request refused: {host} robots.txt disallows all automated paths', 7, 'robots_disallowed')


class ClientError(Exception):
    def __init__(self, message, code=2, category='invalid_input', **details):
        super().__init__(message)
        self.code, self.category, self.details = code, category, details


def wait_seconds(value):
    """Seconds a Retry-After value asks for: a number, or an HTTP date. Neither counts as none."""
    if str(value).strip().isdigit():
        return int(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return 0
    return ((when if when.tzinfo else when.replace(tzinfo=timezone.utc)) - datetime.now(timezone.utc)).total_seconds()


def timestamp(value=None):
    if value is None:
        return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')
    try:
        return datetime.fromtimestamp(float(value) / 1000, timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')
    except (TypeError, ValueError, OverflowError, OSError):
        raise ClientError('source schema failure: invalid lastEditDate', 6, 'malformed_response')


def layer_key(url):
    # ArcGIS service names ignore case, so a differently cased URL must not dodge a review.
    return urllib.parse.unquote(url).lower()


REVIEWED_BY_URL = {layer_key(r['source_url']): r for r in REVIEWED}
CATALOGUED = {layer_key(r['source_url']) for r in CURATED + NZ_CURATED} | set(REVIEWED_BY_URL)
REVIEW_NOTE = "not reviewed: check the layer's own terms and coverage"
LAYER_PATH = re.compile(r'/(?:FeatureServer|MapServer)/\d+$|/ImageServer$')


def provenance(url, org, metadata=None):
    info = REGISTRY[org]
    record = next((r for r in CURATED + NZ_CURATED if r['source_url'] == url), {})
    review = REVIEWED_BY_URL.get(layer_key(url), {})
    if review.get('licence') or review.get('licence_note'):
        record = {k: v for k, v in record.items() if k not in {'licence', 'licence_note'}} | review
    else:
        record = record | review
    licence = record.get('licence') if record else info.get('licence')
    if licence and UNKNOWN_LICENCE.search(licence):
        licence = None
    result = make_provenance(url, info['publisher'], licence=licence)
    metadata = metadata or {}
    edited = (metadata.get('editingInfo') or {}).get('lastEditDate')
    if edited is not None:
        result['latest_data'] = timestamp(edited)
    for key in ('caveat', 'licence_note', 'units', 'repeated_rows'):
        if record.get(key):
            result[key] = record[key]
    if LAYER_PATH.search(url):
        # Listed layers carry checked topic, licence, coverage and caveats; others still open.
        result['reviewed'] = layer_key(url) in CATALOGUED
        if not result['reviewed']:
            result['review_note'] = REVIEW_NOTE
    if info.get('robots_note') and urllib.parse.urlsplit(url).hostname in info.get('robots_hosts', []):
        result['robots_note'] = info['robots_note']
    return result


def cached_meta(filename, retrieved_at):
    return make_provenance(REPO_URL + filename, 'TheColab', retrieved_at=retrieved_at)


def validate_url(url, kind='layer', *, allow_robots_disallowed=False):
    """Validate before connecting, including tenant, REST prefix and operation shape."""
    try:
        p = urllib.parse.urlsplit(url)
        invalid = p.scheme != 'https' or p.username is not None or p.password is not None or p.port is not None or p.query or p.fragment
    except ValueError:
        invalid = True
    if 'p' in locals() and (p.query or p.path.rstrip('/').endswith('/query')):
        raise ClientError('remove ?f=json / query suffix from the copied URL', 7, 'blocked_url')
    if invalid:
        raise ClientError('use an exact allowlisted HTTPS ArcGIS REST URL without query, fragment or credentials', 7, 'blocked_url')
    raw = p.path.removesuffix('/')
    parts = [urllib.parse.unquote(s) for s in raw.split('/')[1:]]
    if not raw.startswith('/') or any(not s or s in {'.', '..'} or any(c in s for c in '/\\%?#') or any(ord(c) < 32 or ord(c) == 127 for c in s) for s in parts):
        raise ClientError('unsafe ArcGIS path', 7, 'blocked_url')
    for org, info in REGISTRY.items():
        for base in info['roots']:
            bp = urllib.parse.urlsplit(base)
            prefix = bp.path.strip('/').split('/')
            if p.hostname != bp.hostname or [s.lower() for s in parts[:len(prefix)]] != [s.lower() for s in prefix]:
                continue
            tail = parts[len(prefix):]
            if info.get('service_allowlist') and tail and tail[0] not in info['service_allowlist']:
                continue
            valid = False
            if kind == 'directory':
                valid = len(tail) <= 2 and not any(s in SERVER_TYPES for s in tail)
            elif kind == 'service':
                valid = 2 <= len(tail) <= 4 and tail[-1] in SERVER_TYPES and not any(s in SERVER_TYPES for s in tail[:-1])
            elif kind == 'layer':
                valid = 3 <= len(tail) <= 5 and tail[-2] in {'FeatureServer', 'MapServer'} and tail[-1].isdigit() and not any(s in SERVER_TYPES for s in tail[:-2])
            if valid:
                canonical = base + ('/' + '/'.join(urllib.parse.quote(s, safe='-_.()') for s in tail) if tail else '')
                if not allow_robots_disallowed:
                    check_robots_allowed(canonical)
                    refuse_excluded(org, tail)
                return org, canonical
    raise ClientError('URL is outside the verified organisation/service allowlist', 7, 'blocked_url')


BURIAL_REFUSAL = 'request refused: cemetery and burial records are left out of this skill'


def refuse_excluded(org, tail):
    """Services a publisher marks for staff or internal use, view-only services, and burial records."""
    names = [s for s in tail if s not in SERVER_TYPES and not s.isdigit()]
    for rule in REGISTRY[org].get('excluded_services', []):
        if any(re.search(rule['pattern'], name, re.I) for name in names):
            raise ClientError(f"request refused: {rule['reason']}", 7, 'excluded_source')
    if field_policy.burial_record(*names):
        raise ClientError(BURIAL_REFUSAL, 7, 'excluded_source')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Refuse before following: a same-host redirect could change the tenant.
        raise ClientError('upstream redirect refused; use the verified canonical route', 7, 'blocked_redirect')


class RequestBudget:
    """Per-command bounds, shared by metadata, discovery and feature requests."""
    def __init__(self, timeout=10):
        self.timeout = timeout
        self.deadline = time.monotonic() + 55
        self.bytes = 0

    def check(self):
        if time.monotonic() >= self.deadline:
            raise ClientError('command exceeded 55-second deadline', 6, 'resource_limit')
        if self.bytes >= 64 * 1024 * 1024:
            raise ClientError('command exceeded 64 MiB aggregate response bound', 6, 'resource_limit')


def upstream_code(code):
    return 2 if code in {400, 404} else 4 if code in {403, 406, 429, 451, 498, 499} else 5


def fetch(url, params=None, kind='layer', query=False, timeout=None, operation=None):
    _, url = validate_url(url, kind)
    budget = ACTIVE_BUDGET or RequestBudget(timeout or 10)
    budget.check()
    seconds = timeout or budget.timeout
    operation = '/query' if query else '/identify' if operation == 'identify' else ''
    request_url = url + operation + '?' + urllib.parse.urlencode({'f': 'json', **(params or {})})
    if len(request_url.encode()) >= 8192:
        raise ClientError('query URL exceeds 8 KB; reduce fields or where expression')
    request = urllib.request.Request(request_url, headers={'User-Agent': 'TheColab-nz-arcgis/1.0', 'Accept': 'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=min(seconds, max(0.1, budget.deadline-time.monotonic()))) as response:
            chunks, size = [], 0
            while True:
                budget.check()
                chunk = response.read1(min(65536, 32 * 1024 * 1024 + 1 - size))
                budget.bytes += len(chunk)
                size += len(chunk)
                if size > 32 * 1024 * 1024:
                    raise ClientError('source response exceeds 32 MiB', 6, 'resource_limit')
                budget.check()
                if not chunk:
                    break
                chunks.append(chunk)
            body = b''.join(chunks)
    except urllib.error.HTTPError as exc:
        raise ClientError(f'network error: HTTP {exc.code}', upstream_code(exc.code), 'upstream_http_failure', retry_after=exc.headers.get('Retry-After')) from None
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:  # the last is a reply cut off part-way
        budget.check()
        reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        hint = 'narrow --bbox/--where or raise --timeout' if operation else 'raise --timeout or retry later' if kind == 'layer' else 'retry later'
        message = f'upstream timed out after {seconds}s; {hint}' if isinstance(reason, TimeoutError) else f'network error: upstream unavailable ({type(reason).__name__})'
        raise ClientError(message, 5, 'upstream_http_failure') from None
    try:
        data = json.loads(body, parse_constant=reject_non_finite)
    except (ValueError, UnicodeError):
        raise ClientError('source schema failure: expected ArcGIS JSON', 6, 'malformed_response') from None
    if not isinstance(data, dict):
        raise ClientError('source schema failure: expected an object', 6, 'malformed_response')
    if data.get('error'):
        error = data['error']
        if not isinstance(error, dict):
            raise ClientError('source schema failure: invalid ArcGIS error', 6)
        details = error.get('details', [])
        parts = [str(error.get('message') or '')]
        if isinstance(details, list):
            parts.extend(d for d in details if isinstance(d, str))
        message = '; '.join(dict.fromkeys(p.strip() for p in parts if p.strip())) or 'unknown failure'
        raise ClientError('ArcGIS error: ' + message[:300], upstream_code(error.get('code')), 'upstream_arcgis_failure')
    return data


def list_value(data, key):
    value = data.get(key)
    if not isinstance(value, list) or not all(isinstance(r, dict) for r in value):
        raise ClientError(f'source schema failure: missing or invalid {key}', 6, 'malformed_response')
    return value


def bbox(value):
    try:
        values = [float(v) for v in value.split(',')]
        a, b, c, d = values
        if not all(math.isfinite(v) for v in values) or not (-180 <= a < c <= 180 and -90 <= b < d <= 90):
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError('bbox must be minLon,minLat,maxLon,maxLat in WGS84, finite and ordered') from None
    return ','.join(str(v) for v in values)


def bounded(maximum):
    def parse(value):
        try:
            n = int(value)
            if not 1 <= n <= maximum:
                raise ValueError
        except ValueError:
            raise argparse.ArgumentTypeError(f'must be between 1 and {maximum}') from None
        return n
    return parse


def fields(value):
    if value != '*' and not all(FIELD.fullmatch(s.strip()) for s in value.split(',')):
        raise argparse.ArgumentTypeError('fields must be * or comma-separated field identifiers')
    return value


def layer_rule(org, url, metadata=None):
    """Return (the organisation's field allowlist or None for every field, withheld field names), or refuse the layer.

    Names a publisher serves openly are returned. Only Flooded NZ has a field
    allowlist: its council describes the public's submissions as private.
    Vehicle identifiers are withheld everywhere. Called before any request
    with metadata=None, then again with the metadata.
    """
    strict = REGISTRY[org].get('field_allowlist')
    if metadata is None:
        return strict, set()
    fields_seen = [f for f in metadata.get('fields') or [] if isinstance(f, dict) and isinstance(f.get('name'), str)]
    if field_policy.burial_record(metadata.get('name'), fields=fields_seen):
        raise ClientError(BURIAL_REFUSAL, 7, 'excluded_source')
    return strict, {f.lower() for f in field_policy.vehicle_id_fields(fields_seen)}


def vehicle_refusal(names):
    return ClientError(f"vehicle identifiers ({', '.join(names)}) are withheld: each identifies one vehicle and so its owner")


def query_fields(org, value, allowed=None, hidden=()):
    strict = REGISTRY[org].get('field_allowlist')
    if not strict:
        value = value if value is not None else '*'
        withheld = [s.strip() for s in value.split(',') if s.strip().lower() in hidden or field_policy.is_vehicle_id(s.strip())]
        if withheld:
            raise vehicle_refusal(withheld)
        return value
    if value is None:
        return ','.join(strict)
    canonical = {f.lower(): f for f in strict}
    selected = [s.strip().lower() for s in value.split(',')]
    if any(s not in canonical for s in selected):
        raise ClientError(f"{org} privacy restriction: --fields must use only {','.join(strict)}; * and other fields are refused")
    return ','.join(canonical[s] for s in selected)


# Tokenizer for --where. Anything not matched here (quoted or dotted identifiers,
# comments, semicolons, backslashes, control characters, unclosed strings) makes
# the whole expression unparseable, so it is refused before any request.
WHERE_TOKEN = re.compile(r"""\s*(?:
    (?P<string>'(?:[^'\\\x00-\x1f\x7f]|'')*')
  | (?P<number>-?\d+(?:\.\d+)?(?![A-Za-z_\d.]))
  | (?P<ident>[A-Za-z_][A-Za-z0-9_]*(?![A-Za-z0-9_.]))
  | (?P<op><>|!=|<=|>=|=|<|>|\(|\)|,)
)""", re.X | re.A)
WHERE_KEYWORDS = {'and', 'or', 'not', 'in', 'is', 'null', 'like', 'between', 'date', 'timestamp'}
# Outside the Flooded NZ allowlist any field or function may be named, with arithmetic; never a statement.
WHERE_ARITHMETIC = re.compile(r'\s*(?:[-+](?!-)|\*|/(?!\*)|\|\|)')
STATEMENT_WORDS = {'select', 'union', 'insert', 'update', 'delete', 'drop', 'exec', 'execute', 'into', 'create', 'alter',
                   'truncate', 'merge', 'grant', 'revoke', 'declare', 'waitfor', 'shutdown'}


def query_where(org, value, allowed=None, hidden=()):
    """Accept one read-only filter expression; refuse subqueries, comments, statements and withheld fields.

    Flooded NZ's filter may name only its allowlisted fields: filters, like
    outputs, can disclose values (e.g. email LIKE 'a%' with count).
    """
    strict = REGISTRY[org].get('field_allowlist')
    allowed = {f.lower() for f in strict or []}
    refusal = (f"{org} privacy restriction: --where may reference only {','.join(strict)} "
               "with literals, comparison operators, parentheses and AND/OR/NOT/IN/IS/NULL/LIKE/BETWEEN/DATE/TIMESTAMP") if strict else (
               '--where must be one read-only filter of fields, literals, operators and functions; '
               'subqueries, comments, semicolons, quoted or dotted names and unclosed strings are refused')
    position, tokens = 0, 0
    text = value.rstrip()
    while position < len(text):
        match = WHERE_TOKEN.match(text, position) or (None if strict else WHERE_ARITHMETIC.match(text, position))
        if not match or match.end() == position:
            raise ClientError(refusal)
        ident = match.groupdict().get('ident')
        if ident is not None:
            word = ident.lower()
            if (strict and word not in allowed and word not in WHERE_KEYWORDS) or word in STATEMENT_WORDS:
                raise ClientError(refusal)
            if not strict and (word in hidden or field_policy.is_vehicle_id(ident)):
                raise vehicle_refusal([ident])
        position, tokens = match.end(), tokens + 1
    if not tokens:
        raise ClientError(refusal)
    return value


REPEAT_NOTE = ('Not reviewed: on consent and permit layers one consent can fill several rows, '
               'so counts are rows, not consents, and a sum can add one volume many times.')


def row_warnings(url, metadata=None):
    """A reviewed layer's own repeated-rows note, or a general one for an unreviewed consent layer."""
    review = REVIEWED_BY_URL.get(layer_key(url))
    if review:
        return [review['repeated_rows']] if review.get('repeated_rows') else []
    path = [urllib.parse.unquote(s) for s in url.split('/rest/services/', 1)[-1].split('/') if s not in SERVER_TYPES]
    return [REPEAT_NOTE] if field_policy.consent_like(*path, (metadata or {}).get('name')) else []


def circle(lat, lon, metres):
    """A polygon just outside the circle, so nothing within the distance is missed (at most 0.4% over)."""
    phi = math.radians(lat)
    a, e2 = 6378137.0, 0.00669438
    w = math.sqrt(1 - e2 * math.sin(phi) ** 2)
    per_lat = math.radians(a * (1 - e2) / w ** 3)
    per_lon = math.radians(a / w * math.cos(phi))
    r = metres / math.cos(math.pi / 36)
    ring = [[round(lon + r * math.sin(t) / per_lon, 6), round(lat + r * math.cos(t) / per_lat, 6)] for t in (i * math.pi / 18 for i in range(36))]
    return json.dumps({'rings': [ring + [ring[0]]], 'spatialReference': {'wkid': 4326}}, separators=(',', ':'))


def has_point(args):
    return getattr(args, 'lat', None) is not None


def check_spatial(args):
    lat, lon, distance = (getattr(args, k, None) for k in ('lat', 'lon', 'distance'))
    if (lat is None) != (lon is None):
        raise ClientError('--lat and --lon must be used together')
    if distance is not None and lat is None:
        raise ClientError('--distance needs --lat and --lon')
    if lat is not None and getattr(args, 'bbox', None):
        raise ClientError('use either --bbox or --lat/--lon, not both')


def filter_params(args, org, allowed=None, hidden=()):
    result = {'where': query_where(org, args.where, allowed, hidden)}
    if args.bbox:
        result.update(geometry=args.bbox, geometryType='esriGeometryEnvelope', inSR=4326, spatialRel='esriSpatialRelIntersects')
    elif has_point(args):
        if args.distance:
            # A polygon works on every server; servers without distance support silently ignore distance=.
            result.update(geometry=circle(args.lat, args.lon, args.distance), geometryType='esriGeometryPolygon')
        else:
            result.update(geometry=f'{args.lon},{args.lat}', geometryType='esriGeometryPoint')
        result.update(inSR=4326, spatialRel='esriSpatialRelIntersects')
    return result


def record_count(url, params=None):
    data = fetch(url, {**(params or {'where': '1=1'}), 'returnCountOnly': 'true'}, query=True)
    count = data.get('count')
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ClientError('source schema failure: missing non-negative count', 6, 'malformed_response')
    return count


def service_layers(url):
    org, url = validate_url(url, 'service')
    data = fetch(url, kind='service')
    rows = []
    if url.endswith('/ImageServer'):
        return [dict(name=data.get('name'), kind='image', **provenance(url, org, data))]
    for key, kind in [('layers', 'layer'), ('tables', 'table')]:
        for row in list_value(data, key) if key in data else []:
            if not isinstance(row.get('id'), int) or row['id'] < 0:
                raise ClientError('source schema failure: invalid layer id', 6, 'malformed_response')
            layer_url = url + '/' + str(row['id'])
            rows.append(dict(row, kind=kind, **provenance(layer_url, org)))
            if field_policy.burial_record(row.get('name')):
                rows[-1]['excluded'] = BURIAL_REFUSAL
    if 'layers' not in data and 'tables' not in data:
        raise ClientError('source schema failure: service has no layers or tables', 6, 'malformed_response')
    return rows


def failure(url, exc):
    return dict(source_url=url, type=ERROR_TYPES[exc.code], message=str(exc))


def tolerable_discovery_error(exc):
    return (exc.code in {4, 5, 6}
            or (exc.code == 2 and exc.category in {'upstream_http_failure', 'upstream_arcgis_failure'})
            or exc.category in {'blocked_redirect', 'robots_disallowed'})


def discover(org, budget, root_index=None):
    roots = REGISTRY[org]['roots']
    if root_index is not None:
        if root_index >= len(roots):
            raise ClientError('root index is outside this organisation registry')
        roots = [roots[root_index]]
    pending = [(r, r, 0) for r in roots]
    rows, seen, requests, failed, root_failures, excluded = [], set(), 0, [], [], []

    def allowed(url, kind):
        try:
            return validate_url(url, kind)
        except ClientError as exc:
            if exc.category != 'excluded_source':
                raise
            excluded.append(dict(source_url=url, reason=str(exc)))
            return None
    while pending and requests < budget:
        url, root, depth = pending.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            validate_url(url, 'directory')
            requests += 1
            data = fetch(url, kind='directory')
            collected = []
            for row in list_value(data, 'services'):
                if row.get('type') not in SERVER_TYPES:
                    continue
                name = row.get('name')
                if not isinstance(name, str) or not name:
                    raise ClientError('source schema failure: invalid service name', 6)
                path = name if depth == 0 or '/' in name else urllib.parse.unquote(url[len(root)+1:]) + '/' + name
                if REGISTRY[org].get('service_allowlist') and path not in REGISTRY[org]['service_allowlist']:
                    continue
                service_url = root + '/' + '/'.join(urllib.parse.quote(s, safe='-_.()') for s in path.split('/')) + '/' + row['type']
                checked = allowed(service_url, 'service')
                if checked is None:
                    continue
                owner, service_url = checked
                if owner != org:
                    raise ClientError('source schema failure: service changed organisation', 6)
                collected.append(dict(name=name, type=row['type'], **provenance(service_url, org)))
            folders = data.get('folders', [])
            if not isinstance(folders, list) or not all(isinstance(f, str) for f in folders):
                raise ClientError('source schema failure: invalid folders', 6)
            children = []
            for folder in folders:
                child = root + '/' + '/'.join(urllib.parse.quote(s, safe='-_.()') for s in folder.split('/'))
                if allowed(child, 'directory') is None:
                    continue
                if depth < 2 and child not in seen:
                    children.append((child, root, depth+1))
            rows.extend(collected)
            pending.extend(children)
        except ClientError as exc:
            if not tolerable_discovery_error(exc):
                raise
            failed.append(failure(url, exc))
            if depth == 0:
                root_failures.append(exc)
            if exc.category == 'resource_limit':
                break
    if len(root_failures) == len(roots):
        raise root_failures[0]
    result = dict(services=rows, requests=requests, truncated=bool(pending or failed), pending_directories=[u for u, _, _ in pending], failed_directories=failed)
    if excluded:
        result['excluded'] = excluded  # left out on purpose, so not counted as truncation
    return result


def feature_oid(feature, attributes, oid):
    if oid in attributes:
        return attributes[oid]
    oid_lower = oid.lower()
    for key, value in attributes.items():
        if isinstance(key, str) and key.lower() == oid_lower:
            return value
    return feature.get('id')


def query_layer(args, url, metadata):
    org, url = validate_url(url)
    allowed, hidden = layer_rule(org, url, metadata)
    defaulted = args.fields in {None, '*'} or args.fields == ','.join(allowed or ['*'])
    args.fields = query_fields(org, args.fields, allowed, hidden)
    published = {f['name'].lower() for f in metadata.get('fields') or [] if isinstance(f.get('name'), str)}
    gone = [f for f in allowed or [] if published and f.lower() not in published]
    if gone and defaulted:
        args.fields = ','.join(f for f in args.fields.split(',') if f not in gone)
        if not args.fields:
            raise ClientError('source schema failure: none of the allowlisted fields are published any more', 6, 'malformed_response')
    params = {**filter_params(args, org, allowed, hidden), 'outFields': args.fields, 'returnGeometry': 'false' if args.format == 'csv' else 'true', 'outSR': 4326}
    oid = metadata.get('objectIdField') or metadata.get('objectIdFieldName')
    if not oid:
        oid = next((f['name'] for f in metadata.get('fields', []) if f.get('type') == 'esriFieldTypeOID'), None)
    if oid and not FIELD.fullmatch(oid):
        raise ClientError('source schema failure: invalid object ID field', 6)
    if allowed and oid and oid.lower() not in {f.lower() for f in allowed}:
        raise ClientError('source schema failure: object ID field is outside the organisation field allowlist', 6, 'malformed_response')
    if oid and args.fields != '*' and oid.lower() not in {s.strip().lower() for s in args.fields.split(',')}:
        params['outFields'] += ',' + oid
    output_fields = {s.strip().lower() for s in params['outFields'].split(',')} if allowed else None
    page_size = metadata.get('maxRecordCount') or 1000
    if isinstance(page_size, bool) or not isinstance(page_size, int) or page_size < 1:
        raise ClientError('source schema failure: invalid record limit', 6)
    page_size = min(200, page_size, args.limit)
    fmt = 'geojson' if args.format == 'geojson' else 'json'
    features, offsets, seen, reasons = [], [], set(), []
    missing = 0
    expected = None
    total = None
    truncated = False
    incomplete = False
    def add_page(page, requested=None):
        if fmt == 'geojson' and page.get('type') != 'FeatureCollection':
            raise ClientError('source schema failure: expected a GeoJSON FeatureCollection', 6)
        batch = list_value(page, 'features')
        for feature in batch:
            attributes = feature.get('properties' if fmt == 'geojson' else 'attributes')
            if not isinstance(attributes, dict):
                raise ClientError('source schema failure: feature has no attributes/properties', 6)
            if output_fields is not None:
                # Do not expose extra attributes even if upstream ignores outFields.
                attributes = {k: v for k, v in attributes.items() if k.lower() in output_fields}
            elif hidden:
                attributes = {k: v for k, v in attributes.items() if k.lower() not in hidden}
            feature['properties' if fmt == 'geojson' else 'attributes'] = attributes
            identity = feature_oid(feature, attributes, oid) if oid else None
            if oid and (type(identity) is not int or identity in seen or (requested is not None and identity not in requested)):
                raise ClientError('source paging repeated, omitted or returned an unexpected object ID', 6, 'paging_failure')
            if identity is not None:
                seen.add(identity)
        if len(features) + len(batch) > args.limit:
            raise ClientError('source paging exceeded requested feature limit', 6, 'paging_failure')
        features.extend(batch)
        return batch
    try:
        if oid:
            # No outSR on the ID selection: reprojection must not remove IDs.
            data = fetch(url, {**filter_params(args, org, allowed, hidden), 'returnIdsOnly': 'true', 'returnGeometry': 'false'}, query=True)
            ids = data.get('objectIds')
            if ids is None and data.get('objectIdFieldName'):
                ids = []
            if not isinstance(ids, list):
                raise ClientError('source schema failure: invalid objectIds', 6)
            if any(type(i) is not int for i in ids) or len(set(ids)) != len(ids):
                raise ClientError('source schema failure: invalid objectIds', 6)
            if data.get('exceededTransferLimit'):
                incomplete = True
                reasons.append('server truncated object ID selection')
            total = len(ids)
            expected = sorted(ids)[:args.limit]
            truncated = incomplete or total > args.limit
            index = 0
            while index < len(expected):
                wanted = expected[index:index+page_size]
                # Keep even large 64-bit ID batches below the 8 KB URL bound.
                while len((url + '/query?' + urllib.parse.urlencode(dict(params, f=fmt, objectIds=','.join(map(str, wanted))))).encode()) >= 8192 and len(wanted) > 1:
                    wanted = wanted[:len(wanted)//2]
                offsets.append(index)
                page = fetch(url, dict(params, f=fmt, objectIds=','.join(map(str, wanted))), query=True)
                add_page(page, set(wanted))
                index += len(wanted)
            missing = len(set(expected) - seen)
            if missing:
                incomplete = truncated = True
                reasons.append('server omitted requested object IDs (possibly during reprojection)')
        else:
            supports = metadata.get('advancedQueryCapabilities', {}).get('supportsPagination', False)
            for _ in range(50):
                offset = len(features)
                wanted = min(page_size, args.limit-offset)
                if wanted <= 0:
                    break
                offsets.append(offset)
                page = fetch(url, dict(params, f=fmt, resultOffset=offset, resultRecordCount=wanted), query=True)
                batch = add_page(page)
                more = bool(page.get('exceededTransferLimit') or (page.get('properties') or {}).get('exceededTransferLimit')) or len(batch) == wanted
                if not more or not supports or not batch:
                    break
            total = record_count(url, filter_params(args, org, allowed, hidden))
            if len(features) < min(total, args.limit):
                incomplete = True
                reasons.append('returned fewer features than the count selection')
            truncated = incomplete or total > len(features)
    except ClientError as exc:
        # Features that did arrive are kept when a later request fails, however it fails. Only paging that
        # repeats or invents records casts doubt on them. With none, and no count, nothing is
        # known: an empty answer would read as 'nothing there'.
        cut_short = exc.category == 'resource_limit'
        if exc.category == 'paging_failure' or (not features and not (cut_short and total is not None)):
            raise
        incomplete = truncated = True
        wait = exc.details.get('retry_after')
        reasons.append(str(exc) + (f' (retry after: {wait})' if wait else ''))
        if expected is not None:
            missing = len(set(expected)-seen)
    if oid:
        key = 'properties' if fmt == 'geojson' else 'attributes'
        features.sort(key=lambda f: feature_oid(f, f[key], oid))
    result = dict(features=features, spatial_reference={'wkid': 4326}, geometry_type=metadata.get('geometryType'), feature_count=len(features), truncated=truncated, incomplete=incomplete, result_offsets=offsets, limit=args.limit, ordering='object_id' if oid else 'unordered')
    if total is not None:
        result['matched_count'] = total
    if oid:
        result['missing_object_ids_count'] = missing
    else:
        result['warnings'] = ['No object ID field; ordering and duplicate detection are unavailable.']
    if reasons:
        result['truncation_reasons'] = reasons
    if hidden:
        result['withheld_fields'] = sorted(hidden)
    if gone and defaulted:
        result.setdefault('warnings', []).append('The publisher no longer offers these allowlisted fields: ' + ', '.join(gone))
    repeated = row_warnings(url, metadata)
    if repeated:
        result['warnings'] = result.get('warnings', []) + repeated
    return result


# Which regional and district council areas a point (or circle) touches.
AREAS_URL = 'https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/Meshblock_Higher_Geographies_2026/FeatureServer/0'
AREA_FIELDS = {'region': 'REGC2025_V1_00', 'region_name': 'REGC2025_V1_00_NAME', 'district': 'TA2026_V1_00', 'district_name': 'TA2026_V1_00_NAME'}


def council_areas(args):
    spatial = argparse.Namespace(where='1=1', bbox=None, lat=args.lat, lon=args.lon, distance=args.distance)
    data = fetch(AREAS_URL, {**filter_params(spatial, 'stats'), 'outFields': ','.join(AREA_FIELDS.values()), 'returnDistinctValues': 'true', 'returnGeometry': 'false'}, query=True)
    rows = [f.get('attributes') for f in list_value(data, 'features')]
    if data.get('exceededTransferLimit') or not all(isinstance(r, dict) and AREA_FIELDS['region'] in r and AREA_FIELDS['district'] in r for r in rows):
        raise ClientError('source schema failure: council area lookup is incomplete', 6, 'malformed_response')
    return [{k: r.get(v) for k, v in AREA_FIELDS.items()} for r in rows]


def covers(coverage, areas):
    return any(a['region'] in coverage.get('regions', []) or a['district'] in coverage.get('districts', []) for a in areas)


def other_councils(coverage, areas):
    """Names of the councils a search circle reaches that the layer does not cover; open sea belongs to none."""
    missed = set()
    for a in areas:
        if not covers(coverage, [a]):
            code, name = ('region', 'region_name') if coverage.get('regions') else ('district', 'district_name')
            if a[code] not in {None, '99', '999'}:
                missed.add(a[name] or a[code])
    return sorted(missed)


def project(lat, lon, wkid):
    """WGS84 to the grids NZ layers declare extents in; None when the grid is not handled."""
    if wkid in {4326, 4167}:
        return lon, lat
    if wkid in {3857, 102100}:
        return 6378137.0 * math.radians(lon), 6378137.0 * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
    if wkid == 3994:  # WGS 84 / Mercator 41, which MPI's marine layers use
        e = math.sqrt((2 - 1 / 298.257223563) / 298.257223563)
        phi, true = math.radians(lat), math.radians(41)
        scale = 6378137.0 * math.cos(true) / math.sqrt(1 - (e * math.sin(true)) ** 2)
        stretch = ((1 - e * math.sin(phi)) / (1 + e * math.sin(phi))) ** (e / 2)
        return scale * math.radians((lon - 100 + 180) % 360 - 180), scale * math.log(math.tan(math.pi / 4 + phi / 2) * stretch)
    if wkid != 2193:
        return None
    a, f, k0 = 6378137.0, 1 / 298.257222101, 0.9996
    e2 = f * (2 - f)
    phi, lam = math.radians(lat), math.radians((lon - 173 + 180) % 360 - 180)
    n = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    t, ep = math.tan(phi) ** 2, e2 / (1 - e2)
    c, A = ep * math.cos(phi) ** 2, lam * math.cos(phi)
    m = a * ((1 - e2/4 - 3*e2**2/64 - 5*e2**3/256) * phi - (3*e2/8 + 3*e2**2/32 + 45*e2**3/1024) * math.sin(2*phi)
             + (15*e2**2/256 + 45*e2**3/1024) * math.sin(4*phi) - (35*e2**3/3072) * math.sin(6*phi))
    x = 1600000 + k0 * n * (A + (1 - t + c) * A**3/6 + (5 - 18*t + t*t + 72*c - 58*ep) * A**5/120)
    y = 10000000 + k0 * (m + n * math.tan(phi) * (A*A/2 + (5 - t + 9*c + 4*c*c) * A**4/24 + (61 - 58*t + t*t + 600*c - 330*ep) * A**6/720))
    return x, y


def inside_extent(metadata, args):
    """True/False against the layer's own published extent, or None when it cannot be checked."""
    extent = metadata.get('extent') or metadata.get('fullExtent') or {}
    try:
        box = [float(extent[k]) for k in ('xmin', 'ymin', 'xmax', 'ymax')]
        reference = extent.get('spatialReference') or {}
        xy = project(args.lat, args.lon, reference.get('latestWkid') or reference.get('wkid'))
        if xy is None or not all(map(math.isfinite, box)) or box[0] > box[2] or box[1] > box[3]:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    # Pad by the search distance (plus map-projection stretch) so the edge is never called outside.
    degrees = abs(box[2]) <= 180 and (reference.get('wkid') in {4326, 4167})
    pad = ((args.distance or 0) + 100) / math.cos(math.radians(args.lat)) / (111000 if degrees else 1)
    return box[0] - pad <= xy[0] <= box[2] + pad and box[1] - pad <= xy[1] <= box[3] + pad


UNKNOWN_COVERAGE = 'Nothing was returned here, but whether the layer covers this place could not be checked. Do not read this as nothing being there.'


def point_status(args, org, url, metadata, count, areas=None):
    """Say whether an empty answer is a real 'nothing here' or a place the layer never covered."""
    coverage = REVIEWED_BY_URL.get(layer_key(url), {}).get('coverage', {})
    result = {'point': {'lat': args.lat, 'lon': args.lon, 'distance_m': args.distance or 0}}
    if coverage.get('area'):
        result['coverage'] = coverage['area']
    by_council = bool(coverage.get('regions') or coverage.get('districts'))
    if count and not (args.distance and (by_council or coverage.get('not_covered_url'))):
        return dict(result, point_status='feature_found')
    notes, gaps, unknown = [], [], False
    if not count and getattr(args, 'where', None) not in {None, '1=1'}:
        notes.append('The --where filter also applied, so this place may hold features that did not match it.')
    try:
        if by_council:
            areas = council_areas(args) if areas is None else areas
            here = sorted({a['district_name'] or '' for a in areas} | {a['region_name'] or '' for a in areas} - {''})
            result.update(coverage_basis='council boundary', point_is_in=here)
            if not count and not covers(coverage, areas):
                return dict(result, point_status='outside_coverage', **({'note': notes[0]} if notes else {}))
            if coverage.get('partial'):
                result['coverage_basis'] = 'council boundary, but the layer maps only part of it'
                unknown = coverage['partial']
            missed = other_councils(coverage, areas) if args.distance else []
            if missed:
                gaps.append(f"it does not cover {', '.join(missed)}")
        else:
            inside = inside_extent(metadata, args)
            result['coverage_basis'] = 'not checked: the layer publishes no usable extent' if inside is None else 'layer extent (a rectangle, so a gap inside it can still be unmapped)'
            # A rectangle can rule a place out, but only a reviewed layer is known to cover what is inside it.
            unknown = inside is None or not coverage.get('area')
            if inside is False and not count:
                return dict(result, point_status='outside_coverage', **({'note': notes[0]} if notes else {}))
        if coverage.get('not_covered_url'):
            plain = argparse.Namespace(where='1=1', bbox=None, lat=args.lat, lon=args.lon, distance=args.distance)
            if record_count(coverage['not_covered_url'], filter_params(plain, org)):
                result['coverage_basis'] = 'the publisher marks this place as not mapped'
                if not args.distance:
                    return dict(result, point_status='outside_coverage', **({'note': notes[0]} if notes else {}))
                gaps.append('the publisher marks some or all of the circle as not mapped')
    except ClientError as exc:
        if count:
            return dict(result, point_status='feature_found', circle_fully_covered=None,
                        note=f'Whether this layer covers the whole search circle could not be checked ({exc}), so there may be more here than it shows.')
        raise ClientError(f'the layer returned nothing here, but the coverage check failed, so this is not proof of absence: {exc}', exc.code, exc.category, **exc.details) from None
    if unknown and count and isinstance(unknown, str) and not gaps:
        result['circle_fully_covered'] = None
        notes.append(f'{unknown} Parts of the search circle may not be mapped, so there may be more here than it shows.')
    if gaps:
        result['circle_fully_covered'] = False
        notes.append(f"This layer does not map all of the search circle: {'; '.join(gaps)}."
                     + ('' if count else ' Nothing was returned for the rest. Do not read this as nothing being there.'))
    elif unknown and not count:
        notes.append(f'{unknown} Nothing was returned here. Do not read this as nothing being there.' if isinstance(unknown, str) else UNKNOWN_COVERAGE)
    if notes:
        result['note'] = ' '.join(notes)
    return dict(result, point_status='feature_found' if count else 'coverage_unknown' if gaps or unknown else 'no_feature_at_point')


def coverage_in_doubt(row):
    """True when a layer may not map all of the place asked about."""
    return row['point_status'] == 'coverage_unknown' or row.get('circle_fully_covered', True) is not True


def check_geometry(args, metadata):
    if (getattr(args, 'bbox', None) or has_point(args)) and (metadata.get('type') == 'Table' or not metadata.get('geometryType')):
        raise ClientError(('--lat/--lon' if has_point(args) else 'bbox') + ' not supported on tables; use --where')
    if has_point(args) and not args.distance and metadata.get('geometryType') != 'esriGeometryPolygon':
        raise ClientError('this layer holds points or lines, which an exact point almost never touches; add --distance METRES')


NUMERIC = {'esriFieldTypeInteger', 'esriFieldTypeSmallInteger', 'esriFieldTypeBigInteger', 'esriFieldTypeDouble', 'esriFieldTypeSingle'}


def layer_stats(args, org, url, metadata, allowed, hidden):
    if not (metadata.get('supportsStatistics') or (metadata.get('advancedQueryCapabilities') or {}).get('supportsStatistics')):
        raise ClientError('this layer does not support server-side statistics', 7)
    published = {f['name'].lower(): f for f in list_value(metadata, 'fields') if isinstance(f.get('name'), str)}
    def resolve(value, numeric=False):
        if value == '*':
            raise ClientError('name the fields to group by or add up; * is not accepted')
        names = [n for n in (query_fields(org, value, allowed, hidden) if value else '').split(',') if n]
        for name in names:
            field = published.get(name.lower())
            if name == '*' or not field:
                raise ClientError(f'unknown field {name}; run describe to list fields')
            if numeric and field.get('type') not in NUMERIC:
                raise ClientError(f'cannot sum {name}: it is not a number field')
        return [published[n.lower()]['name'] for n in names]
    groups, sums = resolve(args.group_by), resolve(args.sum, True)
    oid = next((f['name'] for f in published.values() if f.get('type') == 'esriFieldTypeOID'), None) or metadata.get('objectIdField')
    if not oid:
        raise ClientError('this layer has no object ID field to count', 7)
    review = REVIEWED_BY_URL.get(layer_key(url), {})
    if sums and review.get('sum_allowed') is False:
        raise ClientError(f"--sum refused: {review['repeated_rows']} The same volume or rate would be added many times.", 7, 'sum_would_double_count')
    warnings = row_warnings(url, metadata)
    if sums and (args.bbox or has_point(args)):
        warnings.append('Sums use the whole of every feature that touches the search area, not just the part inside it.')
    wanted = [('row_count', 'count', oid)] + [(f'sum_{i}', 'sum', name) for i, name in enumerate(sums)]
    params = {**filter_params(args, org, allowed, hidden), 'returnGeometry': 'false', 'outStatistics': json.dumps(
        [{'statisticType': kind, 'onStatisticField': name, 'outStatisticFieldName': out} for out, kind, name in wanted])}
    if groups:
        params.update(groupByFieldsForStatistics=','.join(groups), orderByFields=('sum_0' if sums else 'row_count') + ' DESC')
    data = fetch(url, params, query=True)
    rows = []
    for feature in list_value(data, 'features'):
        found = {str(k).lower(): v for k, v in (feature.get('attributes') or {}).items()}
        if any(k.lower() not in found for k in [out for out, _, _ in wanted] + groups) or type(found['row_count']) is not int:
            raise ClientError('source schema failure: statistics reply lacks the requested columns', 6, 'malformed_response')
        rows.append({'group': {g: found[g.lower()] for g in groups}, 'count': found['row_count'],
                     **({'sums': {name: found[f'sum_{i}'] for i, name in enumerate(sums)}} if sums else {})})
    cut = bool(data.get('exceededTransferLimit'))
    total = record_count(url, filter_params(args, org, allowed, hidden)) if cut else sum(r['count'] for r in rows)
    result = dict(matched_count=total, group_count=None if cut else len(rows), returned_groups=min(len(rows), args.top),
                  truncated=cut or len(rows) > args.top, incomplete=cut)
    if warnings:
        result['warnings'] = warnings
    if cut:
        result['truncation_reasons'] = ['the server returned only its first groups, so the number of groups is unknown']
    return rows[:args.top], result


def identify_image(args, org, url):
    allowed, _ = layer_rule(org, url)
    if args.where:
        query_where(org, args.where, allowed)  # refuse private filters before any request
    metadata = fetch(url, kind='service')
    if 'bandCount' not in metadata:
        raise ClientError('source schema failure: service has no image bands', 6, 'malformed_response')
    allowed, hidden = layer_rule(org, url, metadata)
    where = query_where(org, args.where, allowed, hidden) if args.where else None
    # Without its own spatial reference the server reads the point in the image grid and answers NoData.
    params = {'geometry': json.dumps({'x': args.lon, 'y': args.lat, 'spatialReference': {'wkid': 4326}}), 'geometryType': 'esriGeometryPoint',
              'returnGeometry': 'false', 'returnCatalogItems': 'true'}
    if where:
        params['mosaicRule'] = json.dumps({'mosaicMethod': 'esriMosaicNone', 'where': where})
    data = fetch(url, params, kind='service', operation='identify')
    if 'value' not in data:
        raise ClientError('source schema failure: identify reply has no value', 6, 'malformed_response')
    def number(value):
        parts = [p.strip() for p in str(value).split(',')]
        if any(p.lower() in {'nodata', '', 'none'} for p in parts):
            return None
        try:
            parsed = [float(p) for p in parts]
        except ValueError:
            raise ClientError('source schema failure: identify returned a value that is not a number', 6, 'malformed_response') from None
        return parsed[0] if len(parsed) == 1 else parsed
    items = (data.get('catalogItems') or {}).get('features') or []
    values = (data.get('properties') or {}).get('Values') or []
    if items and len(items) != len(values):
        raise ClientError('source schema failure: image values and rasters do not line up', 6, 'malformed_response')
    keep = {f.lower() for f in allowed or []}
    rows = []
    for item, value in zip(items, values):
        attributes = item.get('attributes') or {}
        if attributes.get('Category') not in {None, 0, 1}:
            continue  # overviews repeat the source rasters
        shown = {k: v for k, v in attributes.items() if (k.lower() in keep if keep else k.lower() not in hidden)}
        if number(value) is not None:
            rows.append({'value': number(value), 'raster': shown})
    if not items and number(data['value']) is not None:
        rows = [{'value': number(data['value']), 'raster': {}}]
    cap = metadata.get('maxRecordCount')
    cut = isinstance(cap, int) and len(items) >= cap
    result = dict(matched_count=len(rows), truncated=cut or len(rows) > args.limit, incomplete=cut)
    status = point_status(args, org, url, metadata, len(rows))
    status['point_status'] = {'feature_found': 'value_found', 'no_feature_at_point': 'no_value_at_point'}.get(status['point_status'], status['point_status'])
    if not rows and where and status['point_status'] == 'no_value_at_point':
        status['note'] = 'No raster matched --where at this point. Check the filter values before reading this as missing data.'
    return metadata, rows[:args.limit], {**result, **status}


def look_up(args, target, distance, areas=None):
    """One layer's answer at a point, as a record that carries its own source and status."""
    org, url = validate_url(target)
    query = argparse.Namespace(where='1=1', bbox=None, lat=args.lat, lon=args.lon, distance=distance or None, fields=None, limit=args.limit, format='csv')
    review = REVIEWED_BY_URL.get(layer_key(url), {})
    coverage = review.get('coverage', {})
    base = dict(layer=review.get('name'), **provenance(url, org))
    if areas is not None and (coverage.get('regions') or coverage.get('districts')) and not covers(coverage, areas):
        return dict(base, **point_status(query, org, url, {}, 0, areas), matched_count=0, features=[])
    layer_rule(org, url)
    metadata = fetch(url)
    if metadata.get('type') != 'Feature Layer':
        raise ClientError(f"not a queryable feature layer (type {metadata.get('type')})", 7)
    check_geometry(query, metadata)
    if metadata.get('geometryType') == 'esriGeometryPoint':
        query.format = 'json'  # coordinates are useful for points; polygons can be megabytes
    data = query_layer(query, url, metadata)
    status = point_status(query, org, url, metadata, data.get('matched_count', data['feature_count']), areas)
    return dict(dict(base, layer=review.get('name') or metadata.get('name')), **provenance(url, org, metadata), **status,
                **{k: data[k] for k in ('matched_count', 'feature_count', 'truncated', 'incomplete', 'truncation_reasons', 'warnings') if k in data}, features=data['features'])


def cut_short(row):
    """True when a layer matched more than is shown, whether the server or --limit cut it."""
    return bool(row.get('incomplete') or row.get('truncated'))


def unsure(row):
    """True when a layer's answer is not the whole answer, or an empty one may only mean it does not map this place."""
    return cut_short(row) or coverage_in_doubt(row)


def at_point(args):
    preset = PRESETS.get(args.target)
    if not preset and not args.target.startswith('https://'):
        raise ClientError(f"unknown preset {args.target}; choose {', '.join(PRESETS)} or give a layer URL")
    if not preset:
        row = look_up(args, args.target, args.distance)
        meta = {k: row[k] for k in ('source_url', 'publisher', 'retrieved_at', 'licence', 'licence_note', 'latest_data', 'caveat') if k in row}
        return dict(result_envelope([row], meta), complete=not unsure(row))
    rows, errors, areas = [], [], None
    try:
        areas = council_areas(args)
    except ClientError as exc:
        errors.append(exc)
    for layer in preset['layers']:
        distance = layer['distance'] if args.distance is None else args.distance
        try:
            # The council lookup used the caller's distance; a preset's own distance needs its own check.
            rows.append(look_up(args, layer['url'], distance, areas if areas is not None and not (distance and args.distance is None) else None))
        except ClientError as exc:
            errors.append(exc)
            wait = {'retry_after': exc.details['retry_after']} if exc.details.get('retry_after') else {}
            org, url = validate_url(layer['url'])
            review = REVIEWED_BY_URL.get(layer_key(url), {})
            rows.append(dict(layer=review.get('name'), **provenance(url, org), point_status='request_failed', error=dict(code=exc.code, type=ERROR_TYPES[exc.code], message=str(exc), **wait), features=[]))
    failed = sum(r['point_status'] == 'request_failed' for r in rows)
    if failed == len(rows):
        waits = [e.details['retry_after'] for e in errors if e.details.get('retry_after')]
        longest = max(waits, key=wait_seconds, default=None)
        raise ClientError(f'request failed for every layer in {args.target}: {errors[-1]}', errors[-1].code, errors[-1].category, **({'retry_after': longest} if longest else {}))
    result = result_envelope(rows, cached_meta('presets.json', timestamp()))
    return dict(result, preset=args.target, note=preset['note'], failed_layers=failed, complete=not failed and not any(map(unsure, rows)))


PLACE_NAMES_URL = 'https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/LINZ_NZ_Place_Names/FeatureServer/0'
PLACE_FIELDS = 'name,status,feat_type,land_district,territorial_authority,maori_name,info_origin,info_description,nzgb_ref,crd_latitude,crd_longitude'
MACRONS = dict(zip('aeiou', 'āēīōū'))


def fold(text):
    return ''.join(c for c in unicodedata.normalize('NFD', str(text)) if not unicodedata.combining(c)).casefold()


def place_filter(text):
    """The Gazetteer search is macron-sensitive ('Taupo' misses 'Taupō'), so ask for both spellings."""
    plain = re.sub(r'\s+', ' ', fold(text)).strip()
    if len(plain) < 3 or not re.fullmatch(r"[a-z0-9 '’\-./()]+", plain):
        raise ClientError('give a place name of at least three letters, without wildcards')
    spots = [i for i, c in enumerate(plain) if c in MACRONS]
    variants = ['']
    for i, c in enumerate(plain):
        options = [c, MACRONS[c]] if i in spots[:4] else ['_'] if c in MACRONS else [c]
        variants = [v + o for v in variants for o in options]
    return plain, ' OR '.join("name LIKE '%" + v.replace("'", "''") + "%'" for v in variants)


def find_places(args):
    plain, where = place_filter(args.name)
    org, url = validate_url(PLACE_NAMES_URL)
    metadata = fetch(url)
    data = query_layer(argparse.Namespace(where=where, bbox=None, lat=None, lon=None, distance=None, fields=PLACE_FIELDS, limit=1000, format='csv'), url, metadata)
    rows = [f['attributes'] for f in data['features'] if plain in fold(f['attributes'].get('name') or '')]
    rows.sort(key=lambda r: (fold(r['name']) != plain, not fold(r['name']).startswith(plain), not str(r.get('status')).startswith('Official'), fold(r['name'])))
    result = dict(result_envelope(rows[:args.limit], provenance(url, org, metadata)), matched_count=len(rows), truncated=data['truncated'] or len(rows) > args.limit, incomplete=data['incomplete'] or data['truncated'])
    if data['truncated']:
        result['truncation_reasons'] = [f"{data['matched_count']} names matched and only 1000 were read: use a longer name"]
    return result


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ClientError(message)


def number_between(low, high):
    def parse(value):
        try:
            n = float(value)
            if not low <= n <= high:
                raise ValueError
        except ValueError:
            raise argparse.ArgumentTypeError(f'must be a number between {low} and {high}') from None
        return n
    return parse


def add_point(q, required=False):
    q.add_argument('--lat', type=number_between(-90, 90), required=required, help='latitude in decimal degrees (WGS84), such as -43.53')
    q.add_argument('--lon', type=number_between(-180, 180), required=required, help='longitude in decimal degrees (WGS84), such as 172.63')


def parser():
    p = Parser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    for command in ['orgs', 'services', 'layers', 'describe', 'query', 'count', 'search', 'stats', 'at', 'identify', 'presets', 'places']:
        q = sub.add_parser(command)
        q.add_argument('--json', action='store_true', help='emit machine-readable JSON with provenance')
        if command in {'services', 'layers'}:
            q.add_argument('org', nargs='?' if command == 'layers' else None, choices=sorted(REGISTRY))
        if command in {'services', 'search'}:
            q.add_argument('--max-requests', type=bounded(50), default=40, help='directory request cap (default 40, maximum 50)')
            q.add_argument('--root', type=int, choices=range(20), help='select a registry root by its zero-based index')
        if command == 'layers':
            q.add_argument('service', nargs='?', help='service name including FeatureServer/MapServer/ImageServer, or allowlisted service URL')
            q.add_argument('--curated', choices=['akl', 'nz', 'reviewed'], help='akl, nz, or reviewed: layers checked for topic, licence, coverage and caveats')
            q.add_argument('--publisher', choices=sorted(REGISTRY), help='filter a curated selection by organisation code')
            q.add_argument('--topic', help='filter the reviewed selection by topic or name text, such as "water takes"')
            q.add_argument('--problem', choices=list(TAGS), help='; '.join(k + ': ' + v for k, v in TAGS.items()))
        if command in {'describe', 'query', 'count', 'stats', 'identify'}:
            q.add_argument('layer_url')
            q.add_argument('--timeout', type=bounded(60), default={'stats': 45, 'identify': 30}.get(command, 10), metavar='SECONDS', help='request timeout 1–60 seconds (default %(default)s)')
        if command in {'query', 'count', 'stats'}:
            q.add_argument('--where', default='1=1', help='ArcGIS read-only SQL attribute filter')
            q.add_argument('--bbox', type=bbox, help='minLon,minLat,maxLon,maxLat (WGS84)')
        if command in {'query', 'count', 'stats', 'at', 'identify'}:
            add_point(q, required=command in {'at', 'identify'})
        if command in {'query', 'count', 'stats', 'at'}:
            q.add_argument('--distance', type=number_between(1, 50000), metavar='METRES', help='search radius around --lat/--lon, 1 to 50000 m')
        if command == 'stats':
            q.add_argument('--group-by', type=fields, help='comma-separated fields to group by')
            q.add_argument('--sum', type=fields, help='comma-separated number fields to add up')
            q.add_argument('--top', type=bounded(2000), default=50, help='largest groups to return (default 50); truncation is reported')
        if command == 'identify':
            q.set_defaults(distance=None)
            q.add_argument('--where', help='filter on raster attributes; describe lists them')
            q.add_argument('--limit', type=bounded(1000), default=100)
        if command == 'at':
            q.add_argument('target', help='a preset name (see presets) or a layer URL')
            q.add_argument('--limit', type=bounded(200), default=20, help='features returned per layer (default 20)')
            q.add_argument('--timeout', type=bounded(60), default=15, metavar='SECONDS')
        if command == 'places':
            q.add_argument('name', help='all or part of a place name, with or without macrons')
            q.add_argument('--limit', type=bounded(200), default=20)
        if command == 'query':
            q.add_argument('--fields', type=fields, help='comma-separated fields (default *: every field the publisher serves, except vehicle identifiers; Flooded NZ uses its field allowlist)')
            q.add_argument('--limit', type=bounded(10000), default=100)
            q.add_argument('--format', choices=['json', 'geojson', 'csv'], default='json')
        if command == 'search':
            q.add_argument('text')
            q.add_argument('--org', required=True, choices=sorted(REGISTRY), help='search only this organisation')
            q.add_argument('--max-services', type=bounded(50), default=20, help='layer listing request cap; results state incomplete coverage')
    return p


def execute(args):
    global ACTIVE_BUDGET
    ACTIVE_BUDGET = RequestBudget(getattr(args, 'timeout', 10))
    command = args.command
    check_spatial(args)
    if command == 'presets':
        return result_envelope([dict(preset=k, description=v['description'], note=v['note'],
                                     layers=[dict(name=REVIEWED_BY_URL[layer_key(x['url'])]['name'], source_url=x['url'], default_distance_m=x['distance'], coverage=REVIEWED_BY_URL[layer_key(x['url'])]['coverage']['area']) for x in v['layers']])
                                for k, v in PRESETS.items()], cached_meta('presets.json', max(r['verified_at'] for r in REVIEWED)))
    if command == 'places':
        return find_places(args)
    if command == 'at':
        return at_point(args)
    if command == 'identify':
        org, url = validate_url(args.layer_url, 'service')
        if not url.endswith('/ImageServer'):
            raise ClientError('identify needs an ImageServer URL; use at, query or count for feature layers')
        metadata, rows, extra = identify_image(args, org, url)
        return dict(result_envelope(rows, provenance(url, org, metadata)), **extra)
    if command == 'orgs':
        verified = max(r['verified_at'] for r in VERIFICATION if r['org'] in REGISTRY and r.get('ok'))
        records = [dict(org=k, roots=v['roots'], publisher=v['publisher'], **{key: v[key] for key in ('robots_note', 'robots_hosts', 'service_allowlist', 'excluded_services') if v.get(key)})
                   for k, v in REGISTRY.items()]
        return result_envelope(records, cached_meta('orgs.json', verified))
    if command == 'layers' and args.curated:
        if args.org or args.service:
            raise ClientError('use layers --curated akl without organisation or service arguments')
        if args.topic and args.curated != 'reviewed':
            raise ClientError('--topic requires --curated reviewed')
        selected = {'akl': CURATED, 'nz': CURATED + NZ_CURATED, 'reviewed': REVIEWED}[args.curated]
        rows = [dict(r) for r in selected if (not args.problem or args.problem in r['problem_tags']) and (not args.publisher or args.publisher == r['org']) and (not args.topic or fold(args.topic) in fold(r['topic'] + ' ' + r['name']))]
        meta = cached_meta('reviewed-layers.json' if args.curated == 'reviewed' else 'layers-auckland.json', max(r['verified_at'] for r in selected))
        if args.curated == 'nz':
            meta['source_urls'] = [REPO_URL + filename for filename in ('layers-auckland.json', 'layers-nz.json')]
        return dict(result_envelope(rows, meta), curated=args.curated, problem=args.problem, tags=TAGS)
    if command in {'services', 'search'}:
        result = discover(args.org, args.max_requests, args.root)
        rows = result.pop('services')
        if command == 'search':
            text = args.text.casefold()
            matches = [dict(r, kind='service') for r in rows if text in r['name'].casefold()]
            examined, failed = 0, []
            ordered = sorted(rows, key=lambda r: text not in r['name'].casefold())
            for row in ordered[:args.max_services]:
                examined += 1
                try:
                    layers = service_layers(row['source_url'])
                except ClientError as exc:
                    if not tolerable_discovery_error(exc):
                        raise
                    failed.append(failure(row['source_url'], exc))
                    if exc.category == 'resource_limit':
                        break
                    continue
                for layer in layers:
                    if text in str(layer.get('name', '')).casefold():
                        matches.append(layer)
            result.update(scanned_services=examined, total_discovered_services=len(ordered), failed_services=failed, truncated=result['truncated'] or examined < len(ordered) or bool(failed))
            rows = matches
        root = REGISTRY[args.org]['roots'][args.root or 0]
        return dict(result_envelope(rows, provenance(root, args.org)), **result)
    if command == 'layers':
        if args.problem or args.publisher or args.topic:
            raise ClientError('--problem, --publisher and --topic require --curated')
        if not args.org or not args.service:
            raise ClientError('layers requires an organisation and service, or --curated akl')
        url = args.service if args.service.startswith('https://') else REGISTRY[args.org]['roots'][0] + '/' + '/'.join(urllib.parse.quote(s, safe='-_.()') for s in args.service.split('/'))
        org, url = validate_url(url, 'service')
        if org != args.org:
            raise ClientError('service does not belong to the selected organisation', 7, 'blocked_organisation')
        return result_envelope(service_layers(url), provenance(url, org))
    if command == 'describe' and args.layer_url.rstrip('/').rsplit('/', 1)[-1] in SERVER_TYPES:
        org, url = validate_url(args.layer_url, 'service')
        metadata = fetch(url, kind='service')
        if not any(k in metadata for k in ('layers', 'bandCount')):
            raise ClientError('source schema failure: service has no layers or image bands', 6)
        row = dict(name=metadata.get('name') or url.split('/')[-2], kind='service', server_type=url.rsplit('/', 1)[-1], capabilities=metadata.get('capabilities'), extent=metadata.get('fullExtent') or metadata.get('extent'), spatial_reference=metadata.get('spatialReference'), service_item_id=metadata.get('serviceItemId'), tile_only='TilesOnly' in (metadata.get('capabilities') or '').split(','))
        if 'bandCount' in metadata and metadata.get('fields'):
            allowed, hidden = layer_rule(org, url, metadata)
            keep = {f.lower() for f in allowed or []}
            row['catalogue_fields'] = [{'name': f['name'], 'type': f.get('type')} for f in list_value(metadata, 'fields') if (f['name'].lower() in keep if keep else f['name'].lower() not in hidden)]
        for key in ('layers', 'tables', 'bandCount', 'pixelType', 'pixelSizeX', 'pixelSizeY', 'minValues', 'maxValues'):
            if key in metadata:
                if key in {'layers', 'tables'}:
                    list_value(metadata, key)
                row[key] = metadata[key]
        return result_envelope([row], provenance(url, org, metadata))
    org, url = validate_url(args.layer_url)
    allowed, _ = layer_rule(org, url)
    if command == 'query':
        args.fields = query_fields(org, args.fields, allowed)
    if command in {'query', 'count', 'stats'}:
        # Refuse private-field filters before any request, including metadata.
        query_where(org, args.where, allowed)
    if command == 'stats':
        for value in (args.group_by, args.sum):
            if value:
                query_fields(org, value, allowed)
    metadata = fetch(url)
    if metadata.get('type') not in {'Feature Layer', 'Table'}:
        raise ClientError(f"not a queryable feature layer (type {metadata.get('type')})", 7)
    check_geometry(args, metadata)
    allowed, hidden = layer_rule(org, url, metadata)
    source = provenance(url, org, metadata)
    if command == 'describe':
        oid = metadata.get('objectIdField') or metadata.get('objectIdFieldName')
        described_fields = list_value(metadata, 'fields')
        withheld = sorted(hidden)
        if allowed or hidden:
            keep = {f.lower() for f in allowed or []}
            kept = [f for f in described_fields if (f.get('name', '').lower() in keep if keep else f.get('name', '').lower() not in hidden)]
            withheld = [f.get('name') for f in described_fields if f not in kept and f.get('type') != 'esriFieldTypeGeometry']
            described_fields = kept
            if keep and oid and oid.lower() not in keep:
                raise ClientError('source schema failure: object ID field is outside the organisation field allowlist', 6, 'malformed_response')
        row = dict(name=metadata.get('name'), fields=described_fields, geometry_type=metadata.get('geometryType'), object_id_field=oid, record_count=record_count(url), editingInfo=metadata.get('editingInfo'), max_record_count=metadata.get('maxRecordCount'), supports_pagination=metadata.get('advancedQueryCapabilities', {}).get('supportsPagination', False))
        if withheld:
            row['withheld_fields'] = withheld
        result = result_envelope([row], source)
        warnings = row_warnings(url, metadata)
        if not oid:
            result['ordering'] = 'unordered'
            warnings = ['No object ID field; ordering and duplicate detection are unavailable.'] + warnings
        if warnings:
            result['warnings'] = warnings
        return result
    if command == 'count':
        count = record_count(url, filter_params(args, org, allowed, hidden))
        extra = point_status(args, org, url, metadata, count) if has_point(args) else {}
        repeated = row_warnings(url, metadata)
        if repeated:
            extra['warnings'] = repeated
        return dict(result_envelope([dict(count=count)], source), **extra)
    if command == 'stats':
        rows, extra = layer_stats(args, org, url, metadata, allowed, hidden)
        if has_point(args):
            extra.update(point_status(args, org, url, metadata, extra['matched_count']))
        return dict(result_envelope(rows, source), **extra)
    data = query_layer(args, url, metadata)
    if has_point(args):
        data.update(point_status(args, org, url, metadata, data.get('matched_count', data['feature_count'])))
    features = data.pop('features')
    envelope = geojson_envelope(features, source) if args.format == 'geojson' else result_envelope(features, source)
    return dict(envelope, **data)


def safe_cell(value):
    return "'" + value if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')) else value


def csv_output(result):
    rows = [f['attributes'] for f in result['results']]
    keys = list(dict.fromkeys(k for row in rows for k in row))
    meta = result['meta']
    provenance_keys = [k for k in ['source_url', 'publisher', 'licence', 'retrieved_at', 'latest_data'] if k in meta]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=[safe_cell(k) for k in keys] + ['provenance_' + k for k in provenance_keys])
    writer.writeheader()
    for row in rows:
        values = {**{safe_cell(k): v for k, v in row.items()}, **{'provenance_' + k: meta[k] for k in provenance_keys}}
        writer.writerow({k: safe_cell(v) for k, v in values.items()})
    return output.getvalue()


def print_terms(record):
    print(f"  Licence: {record.get('licence', 'unknown')}")
    if record.get('licence_note'):
        print(f"  Licence note: {record['licence_note']}")
    if record.get('caveat'):
        print(f"  Caveat: {record['caveat']}")
    if record.get('units'):
        print(f"  Units: {record['units']}")
    if record.get('repeated_rows'):
        print(f"  Rows: {record['repeated_rows']}")
    if record.get('review_note'):
        print(f"  Review: {record['review_note']}")
    if record.get('robots_note'):
        print(f"  robots.txt: {record['robots_note']}")


def human_output(command, result):
    rows = result['results']
    meta = result['meta']
    if command == 'presets':
        for row in rows:
            print(f"{row['preset']}: {row['description']}")
            print(f"  Note: {row['note']}")
    elif command == 'places':
        for row in rows:
            print(f"{row['name']} ({row['feat_type']}, {row['status']}) {row['crd_latitude']},{row['crd_longitude']} {row.get('territorial_authority') or row.get('land_district') or ''}")
            if row.get('info_origin'):
                print(f"  Origin: {row['info_origin'][:300]}")
        print(f"Returned {len(rows)} of {result['matched_count']} names; truncated={result['truncated']}")
        print_terms(meta)
    elif command == 'at':
        for row in rows:
            print(f"{row['layer']}: {row['point_status']}" + (f" ({row.get('matched_count', 'unknown number')} matched, {len(row['features'])} shown)" if row['features'] else ''))
            if row.get('error'):
                print(f"  Error: {row['error']['message']}" + (f" (retry after: {row['error']['retry_after']})" if row['error'].get('retry_after') else ''))
            for feature in row['features']:
                print('  ' + json.dumps({k: v for k, v in feature['attributes'].items() if v not in (None, '', ' ')}, ensure_ascii=False, allow_nan=False))
            print(f"  Source: {row['publisher']} — {row['source_url']}")
            print_terms(row)
            for warning in row.get('warnings', []):
                print(f"  Warning: {warning}")
            for reason in row.get('truncation_reasons', []):
                print(f"  INCOMPLETE: {reason}")
            if row['point_status'] != 'request_failed' and coverage_in_doubt(row):
                print(f"  INCOMPLETE: {row['note']}")
        if result.get('note'):
            print(f"Note: {result['note']}")
        if not result['complete']:
            print('INCOMPLETE: at least one layer failed, was cut short or may not cover this place. If fewer are shown than matched, raise --limit.')
        return
    elif command == 'identify':
        print(f"{result['point_status']}: {len(rows)} of {result['matched_count']} values; truncated={result['truncated']}")
        for row in rows:
            print(f"  {row['value']}  " + json.dumps(row['raster'], ensure_ascii=False, allow_nan=False))
        print_terms(meta)
    elif command == 'stats':
        for row in rows:
            label = ', '.join('(blank)' if v is None else str(v) for v in row['group'].values()) or 'all rows'
            print(f"{label}: {row['count']}" + ''.join(f"; sum {k}={v}" for k, v in row.get('sums', {}).items()))
        print(f"{result['returned_groups']} of {result['group_count'] if result['group_count'] is not None else 'an unknown number of'} groups; {result['matched_count']} rows; truncated={result['truncated']}")
        print_terms(meta)
    elif command == 'orgs':
        for row in rows:
            print(f"{row['org']}: {row['publisher']}")
            for i, root in enumerate(row['roots']):
                print(f"  [{i}] {root}")
    elif command in {'services', 'layers', 'search'}:
        for row in rows:
            print(f"{row.get('name', '')} ({row.get('kind', row.get('type', 'layer'))})")
            print(f"  {row['source_url']}")
            print_terms(row)
        print(f"Returned {len(rows)} records.")
        if result.get('truncated'):
            print('Coverage is incomplete; inspect --json for failed or unvisited entries.')
    elif command == 'describe':
        row = rows[0]
        if row.get('kind') == 'service':
            print(f"{row['name']}: {row['server_type']}; capabilities={row['capabilities']}")
            print_terms(meta)
            for layer in row.get('layers', []):
                print(f"  {layer['id']}: {layer['name']}")
            print(f"Source: {meta['publisher']} — {meta['source_url']}")
            return
        print(f"{row['name']}: {row['geometry_type'] or 'table'}; {row['record_count']} records")
        print_terms(meta)
        for field in row['fields']:
            print(f"  {field['name']}: {field['type']} ({field.get('alias', '')})")
        if row.get('withheld_fields'):
            print(f"  Not returned (vehicle identifiers, or outside this publisher's field allowlist): {', '.join(row['withheld_fields'])}")
    elif command == 'count':
        print(f"Count: {rows[0]['count']}")
        print_terms(meta)
    else:
        print(f"Returned {len(rows)} features; truncated={result['truncated']}; incomplete={result['incomplete']}")
        for reason in result.get('truncation_reasons', []):
            print(f"INCOMPLETE: {reason}")
        print_terms(meta)
        for row in rows[:5]:
            print('  ' + json.dumps(row['attributes'], ensure_ascii=False, allow_nan=False))
    if command != 'identify' and result.get('point_status'):
        print(f"At this point: {result['point_status']}")
    if result.get('point_status') and coverage_in_doubt(result):
        print(f"INCOMPLETE: {result['note']}")
    for warning in result.get('warnings', []):
        print(f"Warning: {warning}")
    print(f"Source: {meta['publisher']} — {meta['source_url']}")


def error_meta(args):
    if args and args.command == 'at' and args.target.startswith('https://'):
        args.layer_url = args.target
    if args and getattr(args, 'layer_url', None):
        try:
            kind = 'service' if args.command in {'describe', 'identify'} and args.layer_url.rstrip('/').rsplit('/', 1)[-1] in SERVER_TYPES else 'layer'
            org, url = validate_url(args.layer_url, kind, allow_robots_disallowed=True)
            return provenance(url, org)
        except ClientError:
            pass
    if args and getattr(args, 'org', None) in REGISTRY:
        org = args.org
        root = REGISTRY[org]['roots'][getattr(args, 'root', None) or 0] if (getattr(args, 'root', None) or 0) < len(REGISTRY[org]['roots']) else REGISTRY[org]['roots'][0]
        service = getattr(args, 'service', None)
        if service:
            try:
                url = service if service.startswith('https://') else root + '/' + service
                owner, url = validate_url(url, 'service', allow_robots_disallowed=True)
                if owner == org:
                    return provenance(url, org)
            except ClientError:
                pass
        return provenance(root, org)
    return make_provenance(REPO_URL + 'orgs.json', PUBLISHERS)


def main(argv=None):
    args = None
    raw = list(sys.argv[1:] if argv is None else argv)
    machine = '--json' in raw or '--format=geojson' in raw or any(
        raw[i:i+2] == ['--format', 'geojson'] for i in range(len(raw))
    )
    try:
        args = parser().parse_args(raw)
        result = execute(args)
        if args.command == 'query' and args.format == 'csv':
            rendered = csv_output(result)
            if args.json:
                print(json.dumps({k: v for k, v in result.items() if k != 'results'} | {'results': [{'format': 'csv', 'csv': rendered}]}, ensure_ascii=False, allow_nan=False))
            else:
                print(rendered, end='')
                print(f"Returned {result['feature_count']} rows; truncated={result['truncated']}", file=sys.stderr)
                if result.get('point_status'):
                    print(f"At this point: {result['point_status']}", file=sys.stderr)
                if result.get('note'):
                    print(f"{'INCOMPLETE' if coverage_in_doubt(result) else 'Note'}: {result['note']}", file=sys.stderr)
                for note in [result['meta'].get('review_note'), result['meta'].get('robots_note'), *result.get('warnings', [])]:
                    if note:
                        print(f"Note: {note}", file=sys.stderr)
                for reason in result.get('truncation_reasons', []):
                    print(f"INCOMPLETE: {reason}", file=sys.stderr)
        elif machine:
            print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        else:
            human_output(args.command, result)
        return 0
    except (ClientError, KeyError, TypeError, AttributeError, ValueError) as exc:
        if not isinstance(exc, ClientError):
            exc = ClientError('source schema failure: ' + str(exc), 6)
        if machine:
            error = error_envelope(exc.code, str(exc), error_meta(args), retry_after=exc.details.get('retry_after'))
            error['error']['reason'] = exc.category
            if args and has_point(args) and exc.code in {4, 5, 6}:
                error['point_status'] = 'request_failed'
            print(json.dumps(error, ensure_ascii=False, allow_nan=False))
        else:
            print(str(exc).replace('\n', ' '), file=sys.stderr)
        return exc.code


if __name__ == '__main__':
    raise SystemExit(main())
