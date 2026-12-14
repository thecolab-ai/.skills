#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,posixpath,sys,urllib.parse,zipfile,io,re,xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
BASE='https://catalogue.data.govt.nz/api/3/action/'
ALLOWED_HOSTS=frozenset({'catalogue.data.govt.nz','www.rbnz.govt.nz'})
ORG='reserve-bank-of-new-zealand'
EXCHANGE_RESOURCE='f16aa755-ba94-4679-8c5f-4c1cb6c2901a'
CHARTS={
 'twi':'{39B96144-129C-4D86-AEA9-DAB75CDE26F4}',
 'retail-rates':'{9E689530-C72C-493C-B41C-C9750BDD2C69}',
}
# Only semantic headers; nzfetch owns the browser fingerprint (User-Agent,
# sec-ch-ua*, Sec-Fetch-*, Accept-Language) as one consistent Chrome set.
BROWSER_HEADERS={
 'Accept':'application/json, text/plain, application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, */*',
 'Referer':'https://www.rbnz.govt.nz/statistics',
}
def die(m,c=1): print(f'rbnz-data: {m}',file=sys.stderr); raise SystemExit(c)
def http_json(url, headers=None, timeout=30):
 try: data = nzfetch.fetch_json(url, timeout=timeout, headers=headers or BROWSER_HEADERS, allowed_hosts=ALLOWED_HOSTS)
 except nzfetch.RateLimited as e: die(f'network error: rate_limited: retry_after={e.retry_after}: {e}', 4)
 except nzfetch.Blocked as e: die(f'network error: {e}', 4)
 except nzfetch.FetchError as e:
  msg = str(e)
  if 'json' in msg.lower() or 'non-json' in msg.lower(): die(f'schema error: {msg}', 6)
  die(f'upstream unavailable: {msg}', 5)
 if not isinstance(data, dict): die(f'schema error: expected JSON object from {url}', 6)
 return data
def http_bytes(url, timeout=60):
 try:
  body,ct,_final = nzfetch.fetch_bytes(url, timeout=timeout, headers=BROWSER_HEADERS, allowed_hosts=ALLOWED_HOSTS)
  return body, ct
 except nzfetch.RateLimited as e: die(f'network error: rate_limited: retry_after={e.retry_after}: {e}', 4)
 except nzfetch.Blocked as e: die(f'network error: {e}', 4)
 except nzfetch.FetchError as e: die(f'upstream unavailable: {e}', 5)
def get(action, params):
 url=BASE+action+'?'+urllib.parse.urlencode({k:v for k,v in params.items() if v is not None})
 data=http_json(url, {'Accept':'application/json'})
 if not data.get('success') or 'result' not in data: die(f'schema error: API returned success=false: {data.get("error")}', 6)
 return data['result'],url
def norm_pkg(p):
 return {'id':p.get('id'),'name':p.get('name'),'title':p.get('title'),'notes':p.get('notes'),'frequency_of_update':p.get('frequency_of_update'),'metadata_modified':p.get('metadata_modified'),'resources':len(p.get('resources') or []),'url':f"https://catalogue.data.govt.nz/dataset/{p.get('name')}"}
def resource_list(pkg):
 return [{k:r.get(k) for k in ['id','name','format','url','datastore_active','last_modified']} for r in pkg.get('resources',[])]
def _col_index(ref):
 if not ref: return None
 m=re.match(r'^([A-Za-z]+)', ref)
 if not m: return None
 idx=0
 for ch in m.group(1).upper(): idx=idx*26+(ord(ch)-64)
 return idx-1
def _resolve_xlsx_target(raw_target):
 if not raw_target: return None
 cleaned=raw_target.replace('\\','/')
 path=posixpath.normpath(cleaned.lstrip('/')) if cleaned.startswith('/') else posixpath.normpath(posixpath.join('xl', cleaned))
 if path.startswith('..') or path=='/': return None
 return path
def parse_xlsx(data, max_rows=8, sheet=None):
 if data.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'):
  die('schema error: legacy .xls binary format is not supported for preview; pass --output to save raw file', 6)
 try:
  with zipfile.ZipFile(io.BytesIO(data)) as z:
   names=set(z.namelist())
   ns={'a':'http://schemas.openxmlformats.org/spreadsheetml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
   shared=[]
   if 'xl/sharedStrings.xml' in names:
    root=ET.fromstring(z.read('xl/sharedStrings.xml'))
    for si in root.findall('.//a:si',ns): shared.append(''.join(t.text or '' for t in si.findall('.//a:t',ns)))
   wb=ET.fromstring(z.read('xl/workbook.xml'))
   rels=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
   relmap={r.attrib.get('Id'):r.attrib.get('Target','') for r in rels}
   sheet_targets=[]; sheets=[]
   for s in wb.findall('.//a:sheet',ns):
    name=s.attrib.get('name') or ''
    rid=s.attrib.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
    path=_resolve_xlsx_target(relmap.get(rid,''))
    sheets.append(name)
    sheet_targets.append((name, path))
   if not sheet_targets:
    die('schema error: workbook contains no worksheets', 6)
   chosen_name=None; target=None
   if sheet is not None:
    for name, path in sheet_targets:
     if name==sheet: chosen_name,target=name,path; break
    if chosen_name is None:
     die(f'schema error: could not find worksheet {sheet!r}; sheets={sheets}', 6)
   else:
    for name, path in sheet_targets:
     if name=='Data': chosen_name,target=name,path; break
    if chosen_name is None:
     chosen_name,target=sheet_targets[0]
   if not target or target not in names:
    die(f'schema error: worksheet target {target!r} missing for {chosen_name!r}; sheets={sheets}', 6)
   root=ET.fromstring(z.read(target))
   rows=[]
   for row in root.findall('.//a:sheetData/a:row',ns):
    vals=[]; next_col=0
    for c in row.findall('a:c',ns):
     col=_col_index(c.attrib.get('r',''))
     if col is None: col=next_col
     next_col=col+1
     t=c.attrib.get('t'); v=c.find('a:v',ns)
     text=''
     if t=='s' and v is not None:
      idx=int(v.text or 0); text=shared[idx] if 0 <= idx < len(shared) else ''
     elif t=='inlineStr':
      text=''.join(x.text or '' for x in c.findall('.//a:t',ns))
     elif v is not None: text=v.text or ''
     if col >= len(vals): vals.extend(['']*(col+1-len(vals)))
     vals[col]=text
    if any(x not in ('',None) for x in vals): rows.append(vals)
    if len(rows)>=max_rows: break
   return {'sheets':sheets,'sheet':chosen_name,'rows':rows}
 except SystemExit:
  raise
 except (zipfile.BadZipFile, KeyError, ET.ParseError, ValueError) as e:
  die(f'schema error: invalid XLSX workbook: {e}', 6)
def choose_resource(pkg, match):
 resources=pkg.get('resources',[])
 if match:
  m=match.lower(); resources=[r for r in resources if m in (r.get('name') or '').lower() or m in (r.get('id') or '').lower() or m in (r.get('url') or '').lower()]
 else:
  resources=[r for r in resources if 'xlsx' in (r.get('url') or '').lower() or 'xls' in (r.get('format') or '').lower()]
 if not resources: die('no matching resource found')
 return resources[0]
def out(d,j):
 if j: print(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False)); return
 if d['kind']=='search':
  print(f"RBNZ datasets for {d['query']!r}: {d['count']} total")
  for x in d['datasets']: print(f"- {x['name']}: {x['title']} | resources {x['resources']}")
 elif d['kind']=='dataset':
  x=d['dataset']; print(f"{x['name']}: {x['title']}"); print((x.get('notes') or '')[:500].replace('\n',' '));
  for r in x.get('resource_list',[])[:12]: print(f"- {r.get('id')} {r.get('name')} [{r.get('format') or '-'}] datastore={r.get('datastore_active')} {r.get('url')}")
 elif d['kind']=='exchange-rates':
  print(f"RBNZ exchange-rate datastore preview: {len(d['records'])} records")
  for r in d['records']: print('- '+json.dumps(r,ensure_ascii=False,allow_nan=False)[:300])
 elif d['kind']=='download':
  print(f"Downloaded {d['bytes']} bytes from {d['resource']['name']}")
  if d.get('output'): print(f"Saved: {d['output']}")
  if d.get('preview'):
   for row in d['preview']['rows']: print('- '+ ' | '.join(row[:8]))
 elif d['kind']=='chart':
  print(f"RBNZ chart {d['chart']}: {d.get('total_points', len(d['data']))} points (showing {len(d['data'])})")
  for row in d['data']: print('- '+json.dumps(row,ensure_ascii=False,allow_nan=False))
def cmd_search(a):
 res,url=get('package_search',{'fq':'organization:'+ORG,'q':a.query,'rows':a.limit})
 out({'kind':'search','source':'rbnz-data','source_url':url,'query':a.query,'count':res.get('count'),'datasets':[norm_pkg(p) for p in res.get('results',[])]},a.json)
def cmd_dataset(a):
 p,url=get('package_show',{'id':a.id}); d=norm_pkg(p); d['resource_list']=resource_list(p)
 out({'kind':'dataset','source':'rbnz-data','source_url':url,'dataset':d},a.json)
def cmd_exchange(a):
 res,url=get('datastore_search',{'resource_id':EXCHANGE_RESOURCE,'limit':a.limit})
 rows=[r for r in res.get('records',[]) if any(v not in (None,'') for k,v in r.items() if k!='_id')]
 out({'kind':'exchange-rates','source':'rbnz-data','source_url':url,'resource_id':EXCHANGE_RESOURCE,'total':res.get('total'),'records':rows[:a.limit]},a.json)
def cmd_download(a):
 p,_=get('package_show',{'id':a.dataset}); r=choose_resource(p,a.match); data,ct=http_bytes(r['url']); preview=None
 if a.preview or (not a.output and r.get('url','').lower().endswith(('.xlsx','.xls'))): preview=parse_xlsx(data,a.rows,a.sheet)
 outpath=None
 if a.output:
  path=Path(a.output); path.write_bytes(data); outpath=str(path)
 out({'kind':'download','source':'rbnz-data','dataset':p.get('name'),'resource':{k:r.get(k) for k in ['id','name','format','url']},'content_type':ct,'bytes':len(data),'output':outpath,'preview':preview},a.json)
def cmd_chart(a):
 cid=CHARTS.get(a.chart,a.chart)
 url='https://www.rbnz.govt.nz/api/cache/chart/data/'+urllib.parse.quote(cid, safe='')
 data=http_json(url)
 all_rows=data.get('Data')
 if not isinstance(all_rows, list): die(f'schema error: expected Data list in chart payload from {url}', 6)
 rows=all_rows[-a.limit:]
 out({'kind':'chart','source':'rbnz-data','source_url':url,'chart':a.chart,'chart_id':cid,'limit':a.limit,'total_points':len(all_rows),'data':rows},a.json)
def main():
 p=argparse.ArgumentParser(description='Discover and fetch RBNZ public data')
 sub=p.add_subparsers(dest='cmd',required=True)
 s=sub.add_parser('search'); s.add_argument('query'); s.add_argument('--limit',type=int,default=10); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_search)
 s=sub.add_parser('dataset'); s.add_argument('id'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_dataset)
 s=sub.add_parser('exchange-rates'); s.add_argument('--limit',type=int,default=5); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_exchange)
 s=sub.add_parser('download'); s.add_argument('dataset'); s.add_argument('--match',help='resource name/id/url substring, e.g. daily or B2'); s.add_argument('--output'); s.add_argument('--preview',action='store_true'); s.add_argument('--sheet',default=None); s.add_argument('--rows',type=int,default=8); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_download)
 s=sub.add_parser('chart'); s.add_argument('chart',help='chart alias: twi, retail-rates, or raw chart GUID'); s.add_argument('--limit',type=int,default=5); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_chart)
 a=p.parse_args()
 if hasattr(a,'limit') and a.limit is not None and a.limit < 1: die('--limit must be at least 1', 2)
 if hasattr(a,'rows') and a.rows is not None and a.rows < 1: die('--rows must be at least 1', 2)
 a.func(a)
if __name__=='__main__': main()
