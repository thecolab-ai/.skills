#!/usr/bin/env python3
from __future__ import annotations
import argparse, html, json, re, sys, urllib.parse, urllib.request, urllib.error
import pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from html.parser import HTMLParser
BASE='https://www.pbtech.co.nz'
# Only semantic headers; nzfetch owns the browser fingerprint (User-Agent,
# sec-ch-ua*, Sec-Fetch-*, Accept-Language) as one consistent Chrome set.
HEADERS={
 'Accept':'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
 'Referer':'https://www.pbtech.co.nz/',
}
def die(m,c=1): print(f'pbtech-nz: {m}',file=sys.stderr); raise SystemExit(c)
def fetch(url):
 if url.startswith('/'): url=BASE+url
 try:
  parsed=urllib.parse.urlparse(url); port=parsed.port
 except ValueError: die('URL must use the declared PB Tech NZ HTTPS host')
 if parsed.scheme!='https' or parsed.hostname not in {'pbtech.co.nz','www.pbtech.co.nz'} or parsed.username is not None or parsed.password is not None or port not in (None,443): die('URL must use the declared PB Tech NZ HTTPS host')
 try:
  body,_ct,final=nzfetch.fetch_bytes(url,headers=HEADERS,timeout=40)
  final_parsed=urllib.parse.urlparse(final)
  if final_parsed.scheme!='https' or final_parsed.hostname not in {'pbtech.co.nz','www.pbtech.co.nz'}: die('PB Tech redirected to an undeclared host')
  return body.decode('utf-8','replace'), final
 except nzfetch.Blocked as e: die(f'network error fetching {url}: {e}')
 except nzfetch.FetchError as e: die(f'failed fetching {url}: {e}')
def clean(s): return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s or ''))).strip()
def abs_url(href):
 if not href: return None
 return href if href.startswith('http') else BASE+'/'+href.lstrip('/')
def price_from(block):
 # Prefer GST-inclusive ginc full price.
 m=re.search(r'<div class="ginc"[^>]*>.*?<span[^>]*class="[^"]*full-price[^"]*"[^>]*>(.*?)</span>', block, re.S)
 if not m: m=re.search(r'<span[^>]*class="[^"]*full-price[^"]*"[^>]*>(\$[0-9,]+(?:\.\d{2})?)</span>', block, re.S)
 if m: return clean(m.group(1))
 m=re.search(r'<span[^>]*class="[^"]*price-dollar[^"]*"[^>]*>(\$[0-9,]+)</span>\s*<span[^>]*class="[^"]*price-cents[^"]*"[^>]*>(\.[0-9]{2})</span>', block, re.S)
 return (m.group(1)+m.group(2)) if m else None
def numeric_price(p):
 if not p: return None
 m=re.search(r'([0-9][0-9,]*(?:\.\d+)?)',p)
 return float(m.group(1).replace(',','')) if m else None
def safe_float(value):
 try: return float(value)
 except (TypeError, ValueError): return None
def positive_int(value):
 try: n=int(value)
 except ValueError as e: raise argparse.ArgumentTypeError('must be a positive integer') from e
 if n<=0: raise argparse.ArgumentTypeError('must be a positive integer')
 return n
VOID_TAGS=frozenset({'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'})
DOC_TAGS=frozenset({'html','body','main'})
class _CardNode:
 __slots__=('tag','start','end','parent','codes')
 def __init__(self,tag,start,parent):
  self.tag=tag; self.start=start; self.end=None; self.parent=parent; self.codes=set()
class _CardDomIndexer(HTMLParser):
 def __init__(self,page):
  super().__init__(convert_charrefs=True)
  self.page=page; self.line_starts=[0]
  idx=page.find('\n')
  while idx!=-1: self.line_starts.append(idx+1); idx=page.find('\n',idx+1)
  self.root=_CardNode('#doc',0,None); self.root.end=len(page)
  self.stack=[self.root]; self.anchors={}
 def _offset(self):
  lineno,col=self.getpos(); return self.line_starts[lineno-1]+col
 def _record_anchor(self,node,start,attrs):
  for k,v in attrs:
   if k=='data-product-code' and v:
    self.anchors[start]=node; cur=node
    while cur is not None: cur.codes.add(v); cur=cur.parent
    return
 def handle_starttag(self,tag,attrs):
  t=tag.lower(); start=self._offset(); raw=self.get_starttag_text() or ''
  node=_CardNode(t,start,self.stack[-1])
  if t=='a': self._record_anchor(node,start,attrs)
  if t in VOID_TAGS: node.end=start+len(raw)
  else: self.stack.append(node)
 def handle_startendtag(self,tag,attrs):
  t=tag.lower(); start=self._offset(); raw=self.get_starttag_text() or ''
  node=_CardNode(t,start,self.stack[-1]); node.end=start+len(raw)
  if t=='a': self._record_anchor(node,start,attrs)
 def handle_endtag(self,tag):
  t=tag.lower(); pos=self._offset(); gt=self.page.find('>',pos); close_end=(gt+1) if gt!=-1 else pos
  for i in range(len(self.stack)-1,0,-1):
   if self.stack[i].tag==t:
    while len(self.stack)-1>i: self.stack.pop().end=pos
    self.stack.pop().end=close_end; return
 def finalize(self):
  end=len(self.page)
  while len(self.stack)>1: self.stack.pop().end=end
def _card_span_for_anchor(indexer, anchor_start, code):
 node=indexer.anchors.get(anchor_start)
 if node is None: return None
 best=None; cur=node.parent
 while cur is not None and cur is not indexer.root:
  if cur.tag in DOC_TAGS or len(cur.codes)!=1 or code not in cur.codes: break
  if cur.end is not None and cur.end-cur.start<=18000: best=(cur.start,cur.end)
  cur=cur.parent
 return best
def parse_cards(page, limit=20):
 if limit<=0: return []
 items=[]; seen=set()
 indexer=_CardDomIndexer(page); indexer.feed(page); indexer.close(); indexer.finalize()
 matches=list(re.finditer(r'<a[^>]+data-product-code=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page, re.S|re.I))
 for idx,m in enumerate(matches):
  code=m.group(1)
  if code in seen: continue
  title=clean(m.group(2)) or clean(re.search(r'title=["\']([^"\']+)',m.group(0)).group(1) if re.search(r'title=["\']([^"\']+)',m.group(0)) else '')
  if len(title)<4: continue
  seen.add(code)
  span=_card_span_for_anchor(indexer,m.start(),code)
  if span is not None:
   start,end=span
  else:
   card_start=m.start()
   for j in range(idx-1,-1,-1):
    if matches[j].group(1)==code: card_start=matches[j].start()
    else: break
   next_start=len(page)
   for j in range(idx+1,len(matches)):
    if matches[j].group(1)!=code: next_start=matches[j].start(); break
   start=card_start; end=min(next_start,m.start()+18000)
  block=page[start:end]
  href=re.search(r'href=["\']([^"\']*product/'+re.escape(code)+r'[^"\']*)["\']', m.group(0), re.I)
  subtitle=''
  hm=re.search(r'<h3[^>]*class="[^"]*np_title[^"]*"[^>]*>(.*?)</h3>', block, re.S|re.I)
  if hm: subtitle=clean(hm.group(1))
  img=re.search(r'<img[^>]+class="[^"]*product-image-thumb[^"]*"[^>]+src=["\']([^"\']+)', block, re.S|re.I)
  stock=re.search(r'<div[^>]+class="[^"]*js-stock-info[^"]*"([^>]*)>(.*?)</div>\s*</div>', block, re.S|re.I)
  attrs=stock.group(1) if stock else ''
  pb_stock=re.search(r'data-stock-pb=["\']([^"\']*)',attrs)
  other_stock=re.search(r'data-stock-other=["\']([^"\']*)',attrs)
  stock_text=clean(stock.group(2)) if stock else None
  price=price_from(block)
  items.append({'code':code,'title':title,'subtitle':subtitle or None,'price':price,'price_nzd':numeric_price(price),'url':abs_url(href.group(1) if href else f'/product/{code}'),'image':img.group(1) if img else None,'stock_pb':pb_stock.group(1) if pb_stock else None,'stock_other':other_stock.group(1) if other_stock else None,'stock_text':stock_text})
  if len(items)>=limit: break
 return items
def parse_product(page, url):
 code=re.search(r'/product/([A-Z0-9]+)',url)
 code=code.group(1) if code else None
 # Restrict extraction to the main product header/top section; detail pages also
 # contain combo/accessory cards that reuse product-card markup.
 h1pos=page.find('<h1')
 top=page[max(0,h1pos-15000):h1pos+90000] if h1pos!=-1 else page[:220000]
 h1=re.search(r'<h1[^>]*class=["\'][^"\']*np_title[^"\']*["\'][^>]*>(.*?)</h1>',top,re.S|re.I)
 h3=re.search(r'<h3[^>]*class=["\'][^"\']*np_title[^"\']*["\'][^>]*>(.*?)</h3>',top,re.S|re.I)
 title=clean((h1.group(1) if h1 else '')+' '+(h3.group(1) if h3 else ''))
 # Main detail price uses ginc spans (accept single or double quotes).
 price=None
 pm=re.search(r"<span\s+class=['\"]ginc['\"][^>]*>.*?<span[^>]*>\$</span>\s*<span[^>]*>([0-9,]+)</span>\s*<span[^>]*>(\.[0-9]{2})</span>",page[:max(220000,h1pos+1000)],re.S|re.I)
 if pm: price='$'+pm.group(1)+pm.group(2)
 if not price:
  sm=re.search(r"<span\s+class=['\"]sticky-price['\"]>(\$[0-9,]+(?:\.\d{2})?)</span>",top,re.S|re.I)
  if sm: price=sm.group(1)
 facts={}
 for label,val in re.findall(r'<span class=["\']fw-semibold["\']>(Brand|MPN|Part #|UPC):?\s*</span>\s*(?:<a[^>]*>)?\s*<span>(.*?)</span>',top,re.S|re.I):
  facts[clean(label)]=clean(val)
 stock=re.search(r'<div[^>]+class=["\'][^"\']*js-stock-info[^"\']*["\']([^>]*)>(.*?)</div>\s*</div>',top,re.S|re.I)
 attrs=stock.group(1) if stock else ''
 pb_stock=re.search(r'data-stock-pb=["\']([^"\']*)',attrs)
 other_stock=re.search(r'data-stock-other=["\']([^"\']*)',attrs)
 img=re.search(r"<meta\s+property=['\"]og:image['\"]\s+content=['\"]([^'\"]+)['\"]",page,re.I)
 return {'code':code or facts.get('Part #'),'title':title or None,'price':price,'price_nzd':numeric_price(price),'url':url,'image':img.group(1) if img else None,'stock_pb':pb_stock.group(1) if pb_stock else None,'stock_other':other_stock.group(1) if other_stock else None,'stock_text':clean(stock.group(2)) if stock else None,'part_number':facts.get('Part #') or code,'mpn':facts.get('MPN'),'brand':facts.get('Brand')}
def parse_stores(page, limit=100, query=None):
 if limit<=0: return []
 rows=[]
 matches=list(re.finditer(r'<div[^>]*class=["\'][^"\']*\bstores\b[^"\']*["\'][^>]*data-coord=["\']\[([^\]]*)\]["\'][^>]*>', page, re.S|re.I))
 footer=re.search(r'<footer\b', page, re.I)
 page_end=footer.start() if footer else len(page)
 for idx,m in enumerate(matches):
  next_start=matches[idx+1].start() if idx+1<len(matches) else page_end
  block=page[m.end():min(next_start,page_end)]; coords=[x.strip() for x in m.group(1).split(',')]
  name=clean(re.search(r'<h3[^>]*class=["\'][^"\']*store-name[^"\']*["\'][^>]*>(.*?)</h3>',block,re.S|re.I).group(1) if re.search(r'<h3[^>]*class=["\'][^"\']*store-name[^"\']*["\'][^>]*>(.*?)</h3>',block,re.S|re.I) else '')
  addr=clean(re.search(r'<h4[^>]*class=["\'][^"\']*card-subtitle[^"\']*["\'][^>]*>(.*?)</h4>',block,re.S|re.I).group(1) if re.search(r'<h4[^>]*class=["\'][^"\']*card-subtitle[^"\']*["\'][^>]*>(.*?)</h4>',block,re.S|re.I) else '')
  phone=clean(re.search(r'href="tel:([^"]+)"[^>]*>(.*?)</a>',block,re.S|re.I).group(2) if re.search(r'href="tel:([^"]+)"[^>]*>(.*?)</a>',block,re.S|re.I) else '')
  link=re.search(r'href="(stores/[^"]+)"',block)
  maps=re.search(r'href="(https://www\.google\.com/maps/[^"]+)"',block)
  txt=clean(block)
  hours='; '.join(re.findall(r'(Monday - Friday\s*:\s*[^<]+|Saturday\s*:\s*[^<]+|Sunday\s*:\s*[^<]+)',block,re.I))
  row={'name':name,'address':addr,'phone':phone or None,'hours':clean(hours) or None,'latitude':safe_float(coords[0]) if coords and coords[0] else None,'longitude':safe_float(coords[1]) if len(coords)>1 and coords[1] else None,'url':abs_url(link.group(1) if link else None),'maps_url':maps.group(1) if maps else None}
  hay=(name+' '+addr+' '+txt).lower()
  if name and (not query or query.lower() in hay): rows.append(row)
  if len(rows)>=limit: break
 return rows
def output(data, as_json):
 if as_json: print(json.dumps(data,indent=2,ensure_ascii=False)); return
 if data['kind']=='search':
  print(f"PB Tech products for {data['query']!r}: {len(data['products'])} shown")
  for p in data['products']: print(f"- {p['code']} {p['title']} — {p.get('price') or 'price n/a'} — {p.get('stock_text') or ''} {p['url']}")
 elif data['kind']=='product':
  p=data['product']; print(f"{p.get('code')}: {p.get('title')} — {p.get('price') or 'price n/a'}"); print(p.get('url'))
  if p.get('stock_text'): print('Stock:',p['stock_text'])
 elif data['kind']=='stores':
  print(f"PB Tech stores: {len(data['stores'])} shown")
  for s in data['stores']: print(f"- {s['name']}: {s['address']} {s.get('phone') or ''} {s.get('url') or ''}")
def cmd_search(a):
 page,url=fetch(BASE+'/search?'+urllib.parse.urlencode({'sf':a.query}))
 products=parse_cards(page,a.limit)
 output({'kind':'search','source':'pbtech-nz','source_url':url,'query':a.query,'products':products},a.json)
def cmd_product(a):
 target=a.code_or_url.strip()
 if target.startswith('http'):
  url=target
 else:
  cleaned=re.sub(r'^/?product/+','',target).strip('/')
  url=BASE+'/product/'+urllib.parse.quote(cleaned,safe='/')
 page,final=fetch(url)
 output({'kind':'product','source':'pbtech-nz','source_url':final,'product':parse_product(page,final)},a.json)
def cmd_stores(a):
 page,url=fetch(BASE+'/stores')
 output({'kind':'stores','source':'pbtech-nz','source_url':url,'query':a.query,'stores':parse_stores(page,a.limit,a.query)},a.json)
def main():
 p=argparse.ArgumentParser(description='Query PB Tech NZ public product and store pages')
 sub=p.add_subparsers(dest='cmd',required=True)
 s=sub.add_parser('search'); s.add_argument('query'); s.add_argument('--limit',type=positive_int,default=10); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_search)
 s=sub.add_parser('product'); s.add_argument('code_or_url'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_product)
 s=sub.add_parser('stores'); s.add_argument('--query'); s.add_argument('--limit',type=positive_int,default=20); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_stores)
 a=p.parse_args(); a.func(a)
if __name__=='__main__': main()
