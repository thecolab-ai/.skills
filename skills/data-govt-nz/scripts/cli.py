#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, math, pathlib, sys, urllib.parse
from typing import Any

# Shared fetch helper — browser UA + rotating-proxy retry to clear IP-reputation
# bot walls (data.govt.nz sits behind Incapsula). Repo lib/, three parents up
# from this scripts/ dir. See lib/nzfetch.py.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / 'lib'))
import nzfetch  # noqa: E402
BASE='https://catalogue.data.govt.nz/api/3/action/'
ALLOWED_HOSTS=('catalogue.data.govt.nz',)

def die(msg, code=1): print(f'data-govt-nz: {msg}', file=sys.stderr); raise SystemExit(code)

def positive_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f'invalid positive integer: {raw!r}') from exc
    if value <= 0:
        raise argparse.ArgumentTypeError(f'limit must be a positive integer, got {value}')
    return value

def _check_finite(value: Any) -> None:
    stack = [value]
    while stack:
        cur = stack.pop()
        if isinstance(cur, float):
            if not math.isfinite(cur):
                die('unexpected response: non-finite number in CKAN payload', code=6)
        elif isinstance(cur, dict):
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)

def _expect_dict(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        die(f'unexpected response: {label} must be a JSON object', code=6)
    return value

def _expect_list(value: Any, label: str, *, allow_none: bool = False) -> list[Any]:
    if value is None and allow_none:
        return []
    if not isinstance(value, list):
        die(f'unexpected response: {label} must be a JSON array', code=6)
    return value

def _opt_str(value: Any, label: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        die(f'unexpected response: {label} must be a string or null', code=6)
    return value

def get(action: str, params: dict[str, Any]):
    url=BASE+action+'?'+urllib.parse.urlencode({k:v for k,v in params.items() if v is not None})
    try:
        data=nzfetch.fetch_json(url, timeout=30, allowed_hosts=ALLOWED_HOSTS)  # direct → rotating proxy on a block
    except nzfetch.RateLimited as e:
        suffix=f' (retry_after={e.retry_after})' if e.retry_after else ''
        die(f'network error: rate_limited: {e}{suffix}', code=4)
    except nzfetch.Blocked as e: die(f'network error: {e}', code=4)
    except nzfetch.FetchError as e:
        msg=str(e); low=msg.lower()
        if 'invalid json from' in low: die(f'schema failure: {msg}', code=6)
        if 'allowlist' in low or 'not allowed' in low: die(f'unsafe operation: {msg}', code=7)
        die(f'network error: {msg}', code=5)
    data=_expect_dict(data, 'CKAN envelope')
    _check_finite(data)
    success=data.get('success')
    if not isinstance(success, bool):
        die(f'unexpected response from {url}: missing boolean success flag', code=6)
    if not success: die(f'API returned success=false from {url}: {data.get("error")}', code=5)
    if 'result' not in data:
        die(f'unexpected response from {url}: missing result field', code=6)
    return data['result'], url

def out(data, as_json):
    _check_finite(data)
    if as_json: print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)); return
    if data.get('kind')=='search':
        print(f"data.govt.nz datasets for {data['query']!r}: {data['count']} total")
        for d in data.get('datasets') or []:
            modified=(d.get('metadata_modified') or '')[:10] or '-'
            print(f"- {d.get('title') or '-'} ({d.get('name') or '-'})")
            print(f"  org: {d.get('organization') or '-'} | resources: {d.get('resource_count',0)} | modified: {modified}")
            if d.get('url'): print(f"  url: {d['url']}")
    elif data.get('kind')=='dataset':
        d=data['dataset']
        resources=d.get('resources') or []
        notes=(d.get('notes') or '').replace('\n',' ').strip()
        print(f"{d.get('title') or '-'} ({d.get('name') or '-'})")
        print(f"org: {d.get('organization') or '-'} | resources: {len(resources)}")
        if notes:
            print(f"{notes[:500]}... (truncated; use --json for full notes)" if len(notes)>500 else notes)
        for r in resources: print(f"- {r.get('name') or r.get('id') or '-'} [{r.get('format') or '-'}] {r.get('url') or ''}")
    elif data.get('kind')=='orgs':
        orgs=data.get('organisations') or []
        print(f"data.govt.nz organisations: {len(orgs)} shown")
        for o in orgs: print(f"- {o.get('title') or o.get('display_name') or o.get('name') or '-'} ({o.get('name') or '-'})")
    elif data.get('kind')=='resource':
        records=data.get('records') or []
        total=data.get('total')
        total_str=str(total) if total is not None else 'unknown'
        print(f"resource {data['resource_id']}: {total_str} records total, {len(records)} shown")
        for rec in records:
            rendered=json.dumps(rec, ensure_ascii=False, allow_nan=False)
            if len(rendered)>300: rendered=f"{rendered[:300]}... (truncated; use --json for full record)"
            print('- '+rendered)

def norm_pkg(p):
    p=_expect_dict(p, 'dataset package')
    raw_org=p.get('organization')
    if raw_org is not None and not isinstance(raw_org, dict):
        die('unexpected response: package.organization must be a JSON object or null', code=6)
    org_name=(_opt_str(raw_org.get('title'), 'organization.title') or _opt_str(raw_org.get('name'), 'organization.name')) if isinstance(raw_org, dict) else None
    resources=_expect_list(p.get('resources'), 'package.resources', allow_none=True)
    for r in resources: _expect_dict(r, 'package.resources[]')
    name=_opt_str(p.get('name'), 'package.name')
    return {
        'id':_opt_str(p.get('id'), 'package.id'),
        'name':name,
        'title':_opt_str(p.get('title'), 'package.title'),
        'notes':_opt_str(p.get('notes'), 'package.notes'),
        'organization':org_name,
        'metadata_modified':_opt_str(p.get('metadata_modified'), 'package.metadata_modified'),
        'resource_count':len(resources),
        'url':f"https://catalogue.data.govt.nz/dataset/{name}" if name else None,
    }

def cmd_search(a):
    if a.limit<=0: die('limit must be a positive integer', code=2)
    res,url=get('package_search',{'q':a.query,'rows':a.limit})
    res=_expect_dict(res, 'package_search result')
    count=res.get('count')
    if isinstance(count, bool) or not isinstance(count, int) or count<0:
        die('unexpected response: package_search count must be a non-negative integer', code=6)
    results=_expect_list(res.get('results'), 'package_search results')
    out({'kind':'search','source':'data-govt-nz','query':a.query,'count':count, 'source_url':url,'datasets':[norm_pkg(p) for p in results]}, a.json)
def cmd_dataset(a):
    p,url=get('package_show',{'id':a.id})
    p=_expect_dict(p, 'package_show result')
    d=norm_pkg(p)
    resources=_expect_list(p.get('resources'), 'package.resources', allow_none=True)
    d['resources']=[{k:_expect_dict(r, 'package.resources[]').get(k) for k in ['id','name','description','format','mimetype','url','created','last_modified','datastore_active']} for r in resources]
    out({'kind':'dataset','source':'data-govt-nz','source_url':url,'dataset':d}, a.json)
def cmd_orgs(a):
    if a.limit<=0: die('limit must be a positive integer', code=2)
    orgs,url=get('organization_list',{'all_fields':'true'})
    orgs=_expect_list(orgs, 'organization_list result')
    for o in orgs: _expect_dict(o, 'organization_list[]')
    orgs=orgs[:a.limit]
    out({'kind':'orgs','source':'data-govt-nz','source_url':url,'organisations':orgs}, a.json)
def cmd_resource(a):
    if a.limit<=0: die('limit must be a positive integer', code=2)
    res,url=get('datastore_search',{'resource_id':a.resource_id,'limit':a.limit})
    res=_expect_dict(res, 'datastore_search result')
    total=res.get('total')
    if total is not None and (isinstance(total, bool) or not isinstance(total, int) or total<0):
        die('unexpected response: datastore_search total must be a non-negative integer', code=6)
    fields=res.get('fields')
    if fields is not None: _expect_list(fields, 'datastore_search fields')
    records=_expect_list(res.get('records'), 'datastore_search records')
    for rec in records: _expect_dict(rec, 'datastore_search records[]')
    out({'kind':'resource','source':'data-govt-nz','source_url':url,'resource_id':a.resource_id,'total':total,'fields':fields,'records':records}, a.json)
def main(argv: list[str] | None = None):
    p=argparse.ArgumentParser(description='Query data.govt.nz public CKAN catalogue')
    sub=p.add_subparsers(dest='cmd', required=True)
    s=sub.add_parser('search'); s.add_argument('query'); s.add_argument('--limit',type=positive_int,default=5); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_search)
    s=sub.add_parser('dataset'); s.add_argument('id'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_dataset)
    s=sub.add_parser('orgs'); s.add_argument('--limit',type=positive_int,default=20); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_orgs)
    s=sub.add_parser('resource'); s.add_argument('resource_id'); s.add_argument('--limit',type=positive_int,default=5); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_resource)
    a=p.parse_args(argv); a.func(a)
if __name__=='__main__': main()
