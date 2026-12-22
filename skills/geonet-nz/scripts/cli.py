#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,math,re,sys,urllib.parse
import pathlib
from datetime import datetime,timezone
from typing import Any
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
BASE='https://api.geonet.org.nz/'
TILDE='https://tilde.geonet.org.nz/v4/'
ALLOWED_GEONET_HOSTS=('api.geonet.org.nz',)
ALLOWED_TILDE_HOSTS=('tilde.geonet.org.nz',)
TILDE_WINDOWS=('30m','6h','1d','2d','7d','30d')
UA='Mozilla/5.0'
# Every value the GeoNet API documents for `quality`. `deleted` means GeoNet has withdrawn the event.
QUALITIES=('best','preliminary','automatic','deleted')
WITHDRAWN_NOTICE='GeoNet has withdrawn this event (quality "deleted"). Do not treat it as an earthquake that happened.'
FELT_NOTICE=('Reports come from the public, in a time window around the quake, so some may describe something else. '
             'Each location shows the strongest report in the area around that point.')
LICENCE='CC BY 3.0 New Zealand, attribute GeoNet (www.geonet.org.nz/policy)'
EXIT_INVALID_INPUT=2
EXIT_BLOCKED=4
EXIT_UPSTREAM_UNAVAILABLE=5
EXIT_SCHEMA_FAILURE=6
EXIT_UNSAFE_OPERATION=7
def die(m,c=EXIT_UPSTREAM_UNAVAILABLE,wait=None):
    wait=nzfetch.wait_with(c,wait)
    if wait and '(retry after:' not in m: m+=f' (retry after: {wait})'
    if wait and '--json' in sys.argv:
        print(json.dumps({'error':'blocked' if c==EXIT_BLOCKED else 'schema_failure' if c==EXIT_SCHEMA_FAILURE else 'source_unavailable','retry_after':wait,'message':m},ensure_ascii=False),file=sys.stderr)
    else: print(f'geonet-nz: {m}',file=sys.stderr)
    raise SystemExit(c)
def _is_finite_number(v: Any) -> bool:
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
def _assert_finite(value: Any) -> None:
    stack=[value]
    while stack:
        item=stack.pop()
        if isinstance(item,float) and not math.isfinite(item):
            die('schema error: non-finite numeric value in upstream response',EXIT_SCHEMA_FAILURE)
        elif isinstance(item,dict):
            stack.extend(item.values())
        elif isinstance(item,(list,tuple)):
            stack.extend(item)
def _fmt_mag(v: Any) -> str:
    return f'M{v:.1f}' if _is_finite_number(v) else 'M-'
def _fmt_depth(v: Any) -> str:
    return f'{v}km' if _is_finite_number(v) else '-'
def positive_int(raw: str) -> int:
    try: value=int(raw)
    except ValueError as exc: raise argparse.ArgumentTypeError(f'invalid positive integer: {raw!r}') from exc
    if value<=0: raise argparse.ArgumentTypeError(f'must be a positive integer, got {value}')
    return value
def finite_float(raw: str) -> float:
    try: value=float(raw)
    except ValueError as exc: raise argparse.ArgumentTypeError(f'invalid float: {raw!r}') from exc
    if not math.isfinite(value): raise argparse.ArgumentTypeError(f'must be a finite number, got {raw!r}')
    return value
def _validate_id(raw: str | None, label: str) -> str:
    if not isinstance(raw,str) or not raw or '..' in raw or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*',raw):
        die(f'invalid {label} {raw!r}',EXIT_INVALID_INPUT)
    return raw
def _safe_url_segment(raw: Any, label: str, unsafe_code: int=EXIT_UNSAFE_OPERATION) -> str:
    if not isinstance(raw,str) or not raw:
        die(f'invalid {label} {raw!r}',EXIT_SCHEMA_FAILURE if unsafe_code==EXIT_UNSAFE_OPERATION else unsafe_code)
    if raw in ('.','..') or '..' in raw or any(ch in raw for ch in ('/','\\','?','#','\r','\n','\x00')):
        die(f'unsafe {label} path segment {raw!r}',unsafe_code)
    return urllib.parse.quote(raw,safe='')
def _fetch_json(url: str, *, accept: str, allowed_hosts: tuple[str,...]):
    try:
        data=nzfetch.fetch_json(url,timeout=30,accept=accept,allowed_hosts=allowed_hosts)
    except nzfetch.RateLimited as e:
        die(f'network error: rate_limited: {nzfetch.error_text(e)}',EXIT_BLOCKED,e.retry_after)
    except nzfetch.Blocked as e:
        die(f'network error: {e}',EXIT_BLOCKED,e.retry_after)
    except nzfetch.FetchError as e:
        msg=str(e); low=msg.lower()
        if any(k in low for k in ('not in the declared allowlist','redirect downgrade','cross-origin redirect','invalid outbound url')):
            die(f'unsafe outbound URL: {msg}',EXIT_UNSAFE_OPERATION)
        if 'invalid json from' in low:
            die(f'schema error: {nzfetch.error_text(e)}',EXIT_SCHEMA_FAILURE,e.retry_after)
        die(f'upstream unavailable: {nzfetch.error_text(e)}',EXIT_UPSTREAM_UNAVAILABLE,e.retry_after)
    _assert_finite(data)
    return data, url
def get(path, params=None):
    url=BASE+path
    if params: url+='?'+urllib.parse.urlencode({k:v for k,v in params.items() if v is not None})
    return _fetch_json(url,accept='application/json,application/vnd.geo+json',allowed_hosts=ALLOWED_GEONET_HOSTS)
def norm_feature(f):
    if not isinstance(f,dict): die('schema error: expected GeoJSON feature object',EXIT_SCHEMA_FAILURE)
    p=f.get('properties'); geom=f.get('geometry')
    if p is None: p={}
    elif not isinstance(p,dict): die('schema error: expected GeoJSON properties object',EXIT_SCHEMA_FAILURE)
    if geom is None: coords=[]
    elif not isinstance(geom,dict): die('schema error: expected GeoJSON geometry object',EXIT_SCHEMA_FAILURE)
    else:
        coords=geom.get('coordinates')
        if coords is None: coords=[]
        elif not isinstance(coords,list): die('schema error: expected GeoJSON coordinates list',EXIT_SCHEMA_FAILURE)
    quality=p.get('quality')
    if quality not in QUALITIES: die(f'schema error: cannot tell whether {p.get("publicID")} was withdrawn: unrecognised quality {quality!r}',EXIT_SCHEMA_FAILURE)
    return {'public_id':p.get('publicID'),'time':p.get('time'),'magnitude':p.get('magnitude'),'depth_km':p.get('depth'),'mmi':p.get('mmi'),'locality':p.get('locality'),'quality':quality,'withdrawn':quality=='deleted','longitude':coords[0] if len(coords)>0 else None,'latitude':coords[1] if len(coords)>1 else None}
def _withdrawn_mark(q): return ' WITHDRAWN by GeoNet, not a real quake' if q.get('withdrawn') else ''
def out(d,j):
    d.setdefault('retrieved_at',datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')); d.setdefault('licence',LICENCE)
    if j:
        try: print(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False))
        except ValueError as e: die(f'schema error: non-finite JSON output: {e}',EXIT_SCHEMA_FAILURE)
        return
    if d['kind']=='quakes':
        print(f"GeoNet earthquakes: {len(d['quakes'])} shown")
        for q in d['quakes']: print(f"- {q.get('public_id')} {_fmt_mag(q.get('magnitude'))} MMI {q.get('mmi')} {q.get('locality')} {q.get('time')} [{q.get('quality')}]{_withdrawn_mark(q)}")
        if d.get('withdrawn_left_out'): print(f"Left out: {d['withdrawn_left_out']} withdrawn by GeoNet (--include-withdrawn shows them)")
        if d.get('feed_oldest'): print(f"The feed holds {d['feed_events']} events back to {d['feed_oldest']}; it is not a full history. Times are UTC.")
    elif d['kind']=='quake':
        qs=d['quakes']; print(f"GeoNet quake {d['public_id']}: {len(qs)} result(s)")
        if d.get('withdrawn'): print(f"WITHDRAWN: {d['notice']}")
        for q in qs: print(f"- {_fmt_mag(q.get('magnitude'))} depth {_fmt_depth(q.get('depth_km'))} {q.get('locality')} {q.get('time')} [{q.get('quality')}]")
    elif d['kind']=='felt':
        q=d['quake']; print(f"GeoNet felt reports for {d['public_id']} ({_fmt_mag(q.get('magnitude'))} {q.get('locality')} {q.get('time')}): {d['total_reports']} felt reports")
        if d['withdrawn']: print(f"WITHDRAWN: {WITHDRAWN_NOTICE}")
        for r in d['reports_by_mmi']: print(f"- MMI {r['mmi']}: {r['reports']} reports")
        print(f"Strongest {len(d['locations'])} of {d['locations_total']} report locations:")
        for r in d['locations']: print(f"- MMI {r['strongest_mmi']} at {r['latitude']:.3f}, {r['longitude']:.3f} ({r['reports']} reports)")
        print(FELT_NOTICE)
    elif d['kind']=='volcanoes':
        print(f"GeoNet volcano alert levels: {len(d['volcanoes'])}")
        for v in d['volcanoes']: print(f"- {v.get('title')}: level {v.get('level')} {v.get('acc')} — {v.get('activity')}")
    elif d['kind']=='news':
        print(f"GeoNet news: {len(d['items'])} shown")
        for n in d['items']: print(f"- {n.get('published')} {n.get('title')} ({n.get('tag')}) {n.get('link')}")
    elif d['kind']=='tilde-domains':
        print(f"Tilde data domains: {len(d['domains'])}")
        for r in d['domains']: print(f"- {r['domain']}: {r['description']} ({r['stations']} stations, latest {r['latest_record']})")
    elif d['kind']=='tilde-stations':
        print(f"Tilde {d['domain']} stations: {len(d['stations'])}")
        for r in d['stations']: print(f"- {r['station']} {r['locality']} ({r['latitude']}, {r['longitude']}) series: {', '.join(r['names'])}")
    elif d['kind']=='tilde-latest':
        print(f"{d['station']} {d['name']} ({d['domain']}, {d['method']}): {d['latest_value']} at {d['latest_time']} UTC")
        print(f"  last {d['window']}: min {d['window_min']} max {d['window_max']} over {d['observations']} observations")
def _require_features(data: Any) -> list[dict[str,Any]]:
    if not isinstance(data,dict) or not isinstance(data.get('features'),list):
        die('schema error: expected GeoJSON FeatureCollection with features list',EXIT_SCHEMA_FAILURE)
    return data['features']
def cmd_quakes(a):
    data,url=get('quake',{'MMI':a.mmi})
    qs=[norm_feature(f) for f in _require_features(data)]
    feed_events=len(qs); feed_oldest=min((q['time'] for q in qs if q.get('time')),default=None)
    if a.min_mag is not None: qs=[q for q in qs if _is_finite_number(q.get('magnitude')) and q['magnitude']>=a.min_mag]
    kept=qs if a.include_withdrawn else [q for q in qs if not q['withdrawn']]
    out({'kind':'quakes','source':'geonet-nz','source_url':url,'mmi':a.mmi,'min_mag':a.min_mag,'feed_events':feed_events,'feed_oldest':feed_oldest,
         'matching':len(kept),'withdrawn_left_out':len(qs)-len(kept),'quakes':kept[:a.limit]},a.json)
def fetch_quake(pid):
    data,url=get('quake/'+urllib.parse.quote(pid,safe=''))
    qs=[norm_feature(f) for f in _require_features(data)]
    if not qs: die(f'GeoNet has no event with ID {pid!r}',EXIT_UPSTREAM_UNAVAILABLE)
    return qs,url
def cmd_quake(a):
    pid=_validate_id(a.public_id,'public_id')
    qs,url=fetch_quake(pid); withdrawn=any(q['withdrawn'] for q in qs)
    out({'kind':'quake','source':'geonet-nz','source_url':url,'public_id':pid,'withdrawn':withdrawn,**({'notice':WITHDRAWN_NOTICE} if withdrawn else {}),'quakes':qs},a.json)
def _count(v: Any) -> int:
    if not isinstance(v,int) or isinstance(v,bool) or v<0: die(f'schema error: expected a felt report count, got {v!r}',EXIT_SCHEMA_FAILURE)
    return v
def cmd_felt(a):
    pid=_validate_id(a.public_id,'public_id')
    qs,_=fetch_quake(pid)
    data,url=get('intensity',{'type':'reported','publicID':pid})
    features=_require_features(data)
    if not isinstance(data.get('count_mmi'),dict): die('schema error: expected felt report counts by MMI',EXIT_SCHEMA_FAILURE)
    total=_count(data.get('count'))
    try: by_mmi=[{'mmi':m,'reports':_count(n)} for m,n in sorted(((int(k),v) for k,v in data['count_mmi'].items()),reverse=True)]
    except ValueError: die('schema error: felt report MMI is not a number',EXIT_SCHEMA_FAILURE)
    rows=[]
    for f in features:
        p=f.get('properties') if isinstance(f,dict) else None; c=(f.get('geometry') or {}).get('coordinates') if p else None
        if not isinstance(p,dict) or not isinstance(c,list) or len(c)<2 or not all(_is_finite_number(v) for v in (*c[:2],p.get('mmi'))): die('schema error: malformed felt report location',EXIT_SCHEMA_FAILURE)
        rows.append({'latitude':c[1],'longitude':c[0],'strongest_mmi':p['mmi'],'reports':_count(p.get('count'))})
    if not total==sum(r['reports'] for r in by_mmi)==sum(r['reports'] for r in rows): die('schema error: GeoNet felt report totals do not add up',EXIT_SCHEMA_FAILURE)
    rows.sort(key=lambda r:(-r['strongest_mmi'],-r['reports']))
    out({'kind':'felt','source':'geonet-nz','source_url':url,'public_id':pid,'withdrawn':qs[0]['withdrawn'],'notice':(WITHDRAWN_NOTICE+' ' if qs[0]['withdrawn'] else '')+FELT_NOTICE,
         'quake':qs[0],'total_reports':total,'reports_by_mmi':by_mmi,'locations_total':len(rows),'locations':rows[:a.limit]},a.json)
def cmd_volcanoes(a):
    data,url=get('volcano/val')
    rows=[]
    for f in _require_features(data):
        if not isinstance(f,dict): die('schema error: expected GeoJSON feature object',EXIT_SCHEMA_FAILURE)
        p=f.get('properties') or {}; c=(f.get('geometry') or {}).get('coordinates') or []
        if not isinstance(p,dict) or not isinstance(c,list): die('schema error: malformed volcano feature',EXIT_SCHEMA_FAILURE)
        rows.append({'id':p.get('volcanoID'),'title':p.get('volcanoTitle'),'level':p.get('level'),'acc':p.get('acc'),'activity':p.get('activity'),'hazards':p.get('hazards'),'longitude':c[0] if len(c)>0 else None,'latitude':c[1] if len(c)>1 else None})
    out({'kind':'volcanoes','source':'geonet-nz','source_url':url,'volcanoes':rows},a.json)
def cmd_news(a):
    data,url=get('news/geonet')
    if not isinstance(data,dict) or not isinstance(data.get('feed'),list) or any(not isinstance(item,dict) for item in data['feed']):
        die('schema error: expected GeoNet news object with feed list',EXIT_SCHEMA_FAILURE)
    out({'kind':'news','source':'geonet-nz','source_url':url,'total':data.get('total'),'items':data['feed'][:a.limit]},a.json)
def tilde_get(path):
    return _fetch_json(TILDE+path,accept='application/json',allowed_hosts=ALLOWED_TILDE_HOSTS)
def tilde_domain_arg(raw):
    if not re.fullmatch(r'[a-z0-9-]+',raw or ''): die(f'invalid Tilde domain {raw!r}; list domains with tilde-domains',EXIT_INVALID_INPUT)
    return raw
def tilde_station_rows(domain_summary):
    rows=[]
    for st in (domain_summary.get('stations') or {}).values():
        names=sorted({n for sc in (st.get('sensorCodes') or {}).values() for n in (sc.get('names') or {})})
        rows.append({'station':st.get('station'),'locality':st.get('stationLocality'),'latitude':st.get('latitude'),'longitude':st.get('longitude'),'names':names})
    return sorted(rows,key=lambda r:r['station'] or '')
def tilde_first_series(domain_summary,station,name):
    """Pick the series with the freshest data (DART water-height only exists during events)."""
    st=(domain_summary.get('stations') or {}).get(station)
    if not st: die(f'unknown station {station!r}; list stations with tilde-stations',EXIT_INVALID_INPUT)
    best=None
    for code in sorted(st.get('sensorCodes') or {}):
        for n,series in sorted((st['sensorCodes'][code].get('names') or {}).items()):
            if name and n!=name: continue
            for method,mrec in sorted((series.get('methods') or {}).items()):
                for aspect,arec in sorted((mrec.get('aspects') or {}).items()):
                    candidate={'name':n,'sensor_code':code,'method':method,'aspect':aspect,'series_latest_record':(arec or {}).get('latestRecord') or ''}
                    if best is None or candidate['series_latest_record']>best['series_latest_record']: best=candidate
    if best is None:
        die(f'station {station!r} has no series named {name!r}; list names with tilde-stations',EXIT_INVALID_INPUT)
    return best
def tilde_series_summary(points):
    if not isinstance(points,list): die('schema error: expected Tilde data points list',EXIT_SCHEMA_FAILURE)
    numeric=[]
    for p in points:
        if not isinstance(p,dict): die('schema error: expected Tilde observation object',EXIT_SCHEMA_FAILURE)
        val=p.get('val')
        if isinstance(val,float) and not math.isfinite(val):
            die('schema error: non-finite observation value in Tilde response',EXIT_SCHEMA_FAILURE)
        if _is_finite_number(val):
            numeric.append(p)
    if not numeric: return None
    vals=[p['val'] for p in numeric]; latest=numeric[-1]
    return {'latest_value':latest['val'],'latest_time':latest.get('ts'),'window_min':min(vals),'window_max':max(vals),'observations':len(vals)}
def cmd_tilde_domains(a):
    data,url=tilde_get('dataSummary/')
    if not isinstance(data,dict) or not isinstance(data.get('domains'),dict):
        die('schema error: expected Tilde dataSummary domains object',EXIT_SCHEMA_FAILURE)
    rows=[{'domain':d.get('domain'),'description':d.get('description'),'stations':d.get('stationCount'),'latest_record':d.get('latestRecord')} for d in data['domains'].values() if isinstance(d,dict)]
    out({'kind':'tilde-domains','source':'geonet-nz','source_url':url,'domains':sorted(rows,key=lambda r:r['domain'] or '')},a.json)
def cmd_tilde_stations(a):
    domain=tilde_domain_arg(a.domain)
    data,url=tilde_get('dataSummary/'+urllib.parse.quote(domain,safe=''))
    if not isinstance(data,dict) or not isinstance(data.get('domain'),dict):
        die('schema error: expected Tilde domain summary object',EXIT_SCHEMA_FAILURE)
    summary=data['domain'].get(domain)
    if not summary: die(f'unknown Tilde domain {domain!r}; list domains with tilde-domains',EXIT_INVALID_INPUT)
    if not isinstance(summary,dict): die('schema error: expected Tilde domain entry object',EXIT_SCHEMA_FAILURE)
    out({'kind':'tilde-stations','source':'geonet-nz','source_url':url,'domain':domain,'stations':tilde_station_rows(summary)},a.json)
def cmd_tilde_latest(a):
    if a.window not in TILDE_WINDOWS: die(f'invalid --window {a.window!r}; allowed: {", ".join(TILDE_WINDOWS)}',EXIT_INVALID_INPUT)
    domain=tilde_domain_arg(a.domain)
    station=_validate_id(a.station,'Tilde station')
    name=_validate_id(a.name,'Tilde series name') if a.name is not None else None
    data,_=tilde_get('dataSummary/'+urllib.parse.quote(domain,safe=''))
    if not isinstance(data,dict) or not isinstance(data.get('domain'),dict):
        die('schema error: expected Tilde domain summary object',EXIT_SCHEMA_FAILURE)
    summary=data['domain'].get(domain)
    if not summary: die(f'unknown Tilde domain {domain!r}; list domains with tilde-domains',EXIT_INVALID_INPUT)
    if not isinstance(summary,dict): die('schema error: expected Tilde domain entry object',EXIT_SCHEMA_FAILURE)
    series=tilde_first_series(summary,station,name)
    segs=[
        _safe_url_segment(domain,'domain',EXIT_INVALID_INPUT),
        _safe_url_segment(station,'station',EXIT_INVALID_INPUT),
        _safe_url_segment(series['name'],'series name',EXIT_UNSAFE_OPERATION),
        _safe_url_segment(series['sensor_code'],'sensor code',EXIT_UNSAFE_OPERATION),
        _safe_url_segment(series['method'],'method',EXIT_UNSAFE_OPERATION),
        _safe_url_segment(series['aspect'],'aspect',EXIT_UNSAFE_OPERATION),
    ]
    path=f"data/{'/'.join(segs)}/latest/{urllib.parse.quote(a.window,safe='')}"
    rows,url=tilde_get(path)
    if not isinstance(rows,list): die('schema error: expected Tilde data list',EXIT_SCHEMA_FAILURE)
    if rows:
        if not isinstance(rows[0],dict): die('schema error: expected Tilde series object',EXIT_SCHEMA_FAILURE)
        points=rows[0].get('data')
        if points is None: points=[]
        elif not isinstance(points,list): die('schema error: expected Tilde data points list',EXIT_SCHEMA_FAILURE)
    else:
        points=[]
    stats=tilde_series_summary(points)
    if not stats:
        hint='another --name' if a.window=='30d' else 'a wider --window or another --name'
        die(f'no observations for {station} {series["name"]} in the last {a.window} (series last recorded {series["series_latest_record"] or "never"}); try {hint}',EXIT_UPSTREAM_UNAVAILABLE)
    out({'kind':'tilde-latest','source':'geonet-nz','source_url':url,'domain':domain,'station':station,**series,'window':a.window,**stats},a.json)
def main():
    p=argparse.ArgumentParser(description='Query GeoNet public feeds')
    sub=p.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('quakes'); s.add_argument('--mmi',type=int,default=3); s.add_argument('--min-mag',type=finite_float); s.add_argument('--limit',type=positive_int,default=10); s.add_argument('--include-withdrawn',action='store_true',help='also list events GeoNet has withdrawn, labelled as such'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_quakes)
    s=sub.add_parser('quake'); s.add_argument('public_id'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_quake)
    s=sub.add_parser('felt'); s.add_argument('public_id'); s.add_argument('--limit',type=positive_int,default=10,help='report locations to list, strongest first'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_felt)
    s=sub.add_parser('volcanoes'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_volcanoes)
    s=sub.add_parser('news'); s.add_argument('--limit',type=positive_int,default=10); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_news)
    s=sub.add_parser('tilde-domains'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_tilde_domains)
    s=sub.add_parser('tilde-stations'); s.add_argument('domain'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_tilde_stations)
    s=sub.add_parser('tilde-latest'); s.add_argument('domain'); s.add_argument('station'); s.add_argument('--name'); s.add_argument('--window',default='6h'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_tilde_latest)
    a=cli_args.parse(p, ); a.func(a)
if __name__=='__main__': main()
