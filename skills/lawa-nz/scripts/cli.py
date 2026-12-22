#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,re,sys,pathlib,urllib.parse,html
from html.parser import HTMLParser
from typing import Any
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import json_reply  # noqa: E402
import nzfetch  # noqa: E402
import workbooks  # noqa: E402
BASE='https://www.lawa.org.nz'
ALLOWED_HOSTS=('www.lawa.org.nz',)
UA='Mozilla/5.0'
def die(m,c=1): print(f'lawa-nz: {m}',file=sys.stderr); raise SystemExit(c)
def get(path, params=None):
    url=BASE+path
    if params: url+='?'+urllib.parse.urlencode({k:v for k,v in params.items() if v is not None})
    try:
        return json_reply.fetch_json(url,timeout=45,accept='application/json,text/plain,*/*',allowed_hosts=ALLOWED_HOSTS), url
    except nzfetch.RateLimited as e: die(f'network error: rate_limited calling {url}: {e}', 4)
    except nzfetch.Blocked as e: die(f'network error calling {url}: {e}', 4)
    except nzfetch.FetchError as e:
        msg=str(e)
        die(msg, 6 if 'invalid JSON' in msg else 5)
    except Exception as e: die(f'failed calling {url}: {e}', 5)
def clean(s): return ' '.join(html.unescape(re.sub('<[^>]+>',' ',s or '')).split())
class CardParser(HTMLParser):
    def __init__(self): super().__init__(); self.cards=[]; self.cur=None; self.in_h=False; self.in_p=False; self.in_grade=False; self.buf=[]
    def _reset_fields(self):
        self.in_h=False; self.in_p=False; self.in_grade=False; self.buf=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        cls=a.get('class','')
        if tag=='a' and a.get('href'):
            self._reset_fields()
            self.cur={'url':urllib.parse.urljoin(BASE,a['href']),'title':'','subtitle':'','grade':''}
        if self.cur is not None and tag=='h6': self.in_h=True; self.buf=[]
        if self.cur is not None and tag=='p': self.in_p=True; self.buf=[]
        if self.cur is not None and tag=='span' and 'grade-icon--label' in cls: self.in_grade=True; self.buf=[]
    def handle_data(self,d):
        if self.in_h or self.in_p or self.in_grade: self.buf.append(d)
    def handle_endtag(self, tag):
        if self.cur is not None and tag=='h6' and self.in_h: self.cur['title']=clean(' '.join(self.buf)); self.in_h=False; self.buf=[]
        elif self.cur is not None and tag=='p' and self.in_p:
            if not self.cur.get('subtitle'): self.cur['subtitle']=clean(' '.join(self.buf))
            self.in_p=False; self.buf=[]
        elif self.cur is not None and tag=='span' and self.in_grade: self.cur['grade']=clean(' '.join(self.buf)); self.in_grade=False; self.buf=[]
        elif tag=='a' and self.cur is not None:
            self.cards.append(self.cur); self.cur=None; self._reset_fields()

def out(d,j):
    if j: print(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False)); return
    if d['kind']=='river-sites':
        print(f"LAWA river sites for {d.get('query') or 'all'}: {d.get('total')} total, {len(d['sites'])} shown")
        for x in d['sites']: print(f"- {x.get('name')} ({x.get('code') or x.get('lawa_id') or x.get('id')}) {x.get('url') or ''}")
    elif d['kind']=='swim-sites':
        print(f"LAWA swim sites for {d.get('query') or 'all'}: {d.get('total')} total, {len(d['sites'])} shown")
        for x in d['sites']: print(f"- {x.get('title')} — {x.get('subtitle')} | {x.get('grade') or '-'} | {x.get('url')}")
    elif d['kind']=='indicators':
        print(f"LAWA indicators: {d.get('total')} total, {len(d['indicators'])} shown")
        for x in d['indicators']: print(f"- {x.get('LawaId')} {x.get('Parameter')}: median={x.get('Median')} band={x.get('NofBand')} trend10={x.get('TrendScore10Year')}")

def norm_site(x):
    return {'id':x.get('Id'),'lawa_id':x.get('ParentLawaId') or x.get('Code'),'name':x.get('Name'),'code':x.get('Code'),'latitude':x.get('Latitude'),'longitude':x.get('Longitude'),'url':urllib.parse.urljoin(BASE,x.get('Url') or ''),'site_type':x.get('SiteType'),'data_type':x.get('DataType'),'has_scientific_data':x.get('HasScientificData'),'has_ecology_data':x.get('HasEcologyData'),'is_background':x.get('IsBackground')}
def cmd_river(a):
    arr,url=get('/umbraco/api/mapservice/RiverQualitySites')
    if not isinstance(arr, list): die('schema error: expected list from RiverQualitySites', 6)
    sites=[norm_site(x) for x in arr if isinstance(x,dict)]
    if a.query:
        q=a.query.lower(); sites=[s for s in sites if q in (s.get('name') or '').lower() or q in (s.get('code') or '').lower() or q in (s.get('url') or '').lower()]
    out({'kind':'river-sites','source':'lawa-nz','source_url':url,'query':a.query,'total':len(sites),'sites':sites[:a.limit]},a.json)
def cmd_swim(a):
    data,url=get('/umbraco/api/swimservice/getswimsites',{'regionid':'','sitetype':'','sortby':'status','siteName':a.query or ''})
    if not isinstance(data, dict) or not isinstance(data.get('ResultList'), list):
        die('schema error: expected dict with ResultList list from getswimsites', 6)
    parser=CardParser()
    for frag in data['ResultList']:
        if not isinstance(frag, str): die('schema error: expected HTML string entries in ResultList', 6)
        parser.feed(frag)
    out({'kind':'swim-sites','source':'lawa-nz','source_url':url,'query':a.query,'total':data.get('TotalResultCount'),'next_index':data.get('NextIndex'),'sites':parser.cards[:a.limit]},a.json)
def cmd_ind(a):
    n,url1=get('/umbraco/api/commonapi/GetNonMciIndicatorDataForAllLocations'); m,url2=get('/umbraco/api/commonapi/GetMciIndicatorDataForAllLocations')
    if not isinstance(n, list) or not isinstance(m, list):
        die('schema error: expected list from LAWA indicator endpoints', 6)
    rows=[x for x in (n+m) if isinstance(x,dict)]
    if a.lawa_id: rows=[r for r in rows if str(r.get('LawaId','')).lower()==a.lawa_id.lower()]
    if a.parameter: rows=[r for r in rows if str(r.get('Parameter','')).lower()==a.parameter.lower()]
    out({'kind':'indicators','source':'lawa-nz','source_url':[url1,url2],'lawa_id':a.lawa_id,'parameter':a.parameter,'total':len(rows),'indicators':rows[:a.limit]},a.json)
WORKBOOK_HELP={
    'air':'daily PM10 and PM2.5 by town: yearly averages, highest days, 10-year trend',
    'lakes':'lake water samples, graded state, trends and Trophic Level Index',
    'groundwater':'groundwater samples (nitrate, E. coli and others), medians and trends',
    'estuaries':'estuary mud, metals and seabed-life results',
    'swim-history':'past swimming-water tests, 2020 onwards, with results by season',
}
ERROR_TYPES={2:'invalid_input',4:'blocked',5:'upstream_unavailable',6:'schema_failure'}
def cmd_workbook(a):
    try: data=workbooks.answer(a.cmd,a)
    except workbooks.WorkbookError as e:
        if a.json:
            now=workbooks.dt.datetime.now(workbooks.dt.timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
            print(json.dumps({'meta':{'source_url':workbooks.DOWNLOAD_PAGE,'publisher':workbooks.PUBLISHER,'retrieved_at':now},'results':[],'error':{'code':e.code,'type':ERROR_TYPES[e.code],'message':str(e)}},indent=2,ensure_ascii=False))
        die(str(e),e.code)
    if a.json: print(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False))
    else: workbooks.show(a.cmd,data)
def main():
    p=argparse.ArgumentParser(description='Query LAWA public environmental data')
    sub=p.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('river-sites'); s.add_argument('--query'); s.add_argument('--limit',type=int,default=20); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_river)
    s=sub.add_parser('swim-sites'); s.add_argument('--query'); s.add_argument('--limit',type=int,default=20); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_swim)
    s=sub.add_parser('indicators'); s.add_argument('--lawa-id'); s.add_argument('--parameter'); s.add_argument('--limit',type=int,default=20); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_ind)
    for name,text in WORKBOOK_HELP.items():
        s=sub.add_parser(name,help=text,description=text)
        s.add_argument('--site',help='words in the site, town, lake, estuary or aquifer-zone name, or a LAWA site id')
        s.add_argument('--region',help='region name, for example Canterbury')
        s.add_argument('--indicator',help='for example PM2.5, E. coli, nitrate')
        s.add_argument('--from',dest='from_date',help='first sample date, YYYY-MM-DD'); s.add_argument('--to',dest='to_date',help='last sample date, YYYY-MM-DD')
        s.add_argument('--samples',type=int,default=0,metavar='N',help='also list the newest N samples for each site')
        s.add_argument('--limit',type=int,default=10,help='maximum sites to show')
        if name=='swim-history':
            s.add_argument('--result',choices=('green','amber','red'),help='with --samples, list only these results')
            s.add_argument('--include-non-routine',action='store_true',help='count follow-up tests as well as routine ones')
        s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_workbook)
    a=p.parse_args(); a.func(a)
if __name__=='__main__': main()
