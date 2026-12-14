#!/usr/bin/env python3
"""Read-only Legacy Aquatics NZ WooCommerce public catalogue CLI."""
from __future__ import annotations
import argparse, datetime as dt, html, json, math, pathlib, re, sys, urllib.error, urllib.parse, urllib.request
from html.parser import HTMLParser
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
BASE="https://legacyaquatics.co.nz"; ALLOWED_HOSTS=("legacyaquatics.co.nz","www.legacyaquatics.co.nz"); UA="TheColabSkills/1.0 (+https://github.com/thecolab-ai/.skills; read-only)"; MAX=50; MAX_BYTES=5_000_000
class CliError(Exception):
 def __init__(self,msg,code=1):
  super().__init__(msg);self.code=code
def allowed(url):
 try:p=urllib.parse.urlparse(url);port=p.port
 except ValueError:return False
 return p.scheme=="https" and p.hostname in {"legacyaquatics.co.nz","www.legacyaquatics.co.nz"} and p.username is None and p.password is None and port in (None,443)
class StorefrontRedirectHandler(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  if not allowed(newurl):raise CliError("refusing redirect outside the Legacy Aquatics HTTPS storefront")
  return super().redirect_request(req,fp,code,msg,headers,newurl)
def stamp(): return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00","Z")
def number(v):
 try:n=int(v)
 except ValueError as e:raise argparse.ArgumentTypeError("must be an integer") from e
 if not 1<=n<=MAX:raise argparse.ArgumentTypeError(f"must be 1-{MAX}")
 return n
def get(url,timeout):
 if not allowed(url):raise CliError("refusing request outside the Legacy Aquatics HTTPS storefront",code=2)
 try:
  body,_ct,final=nzfetch.fetch_bytes(
   url,
   timeout=timeout,
   accept="text/html,application/xhtml+xml",
   expect_json=False,
   allowed_hosts=ALLOWED_HOSTS,
   max_bytes=MAX_BYTES,
  )
 except nzfetch.RateLimited as e:raise CliError(f"network error: rate_limited for {url}: {e}",code=4) from e
 except nzfetch.Blocked as e:raise CliError(f"network error: blocked for {url}: {e}",code=4) from e
 except nzfetch.ResponseTooLarge as e:raise CliError(f"upstream response exceeded the 5 MB safety limit: {e}",code=6) from e
 except nzfetch.FetchError as e:raise CliError(f"network error for {url}: {e}",code=5) from e
 if not allowed(final):raise CliError("refusing response outside the Legacy Aquatics HTTPS storefront",code=6)
 if len(body)>MAX_BYTES:raise CliError("upstream response exceeded the 5 MB safety limit",code=6)
 return body.decode("utf-8","replace"),final
def clean(v):return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",v))).strip()
class ProductMetadataParser(HTMLParser):
 def __init__(self):super().__init__();self.meta={};self.json_ld=[];self._in_json_ld=False;self._script=[]
 def handle_starttag(self,tag,attrs):
  values={key.casefold():value for key,value in attrs if value is not None}
  if tag.casefold()=="meta":
   key=(values.get("property") or values.get("name") or "").casefold()
   if key and "content" in values:self.meta[key]=values["content"]
  if tag.casefold()=="script" and values.get("type","").casefold()=="application/ld+json":self._in_json_ld=True;self._script=[]
 def handle_data(self,data):
  if self._in_json_ld:self._script.append(data)
 def handle_endtag(self,tag):
  if tag.casefold()=="script" and self._in_json_ld:self.json_ld.append("".join(self._script));self._in_json_ld=False
def amount(value):
 try:
  raw=str(value).strip()
  if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?",raw):return None
  price=float(raw.replace(",",""))
 except (TypeError,ValueError):return None
 return round(price,2) if math.isfinite(price) and price>=0 else None
def product_nodes(value):
 if isinstance(value,dict):
  kind=value.get("@type",[]);kinds=kind if isinstance(kind,list) else [kind]
  if any(str(item).casefold()=="product" for item in kinds):yield value
  for child in value.values():yield from product_nodes(child)
 elif isinstance(value,list):
  for child in value:yield from product_nodes(child)
def json_ld_products(raw):
 try:return list(product_nodes(json.loads(raw)))
 except (ValueError,RecursionError):return []
def product_price(page):
 parser=ProductMetadataParser();parser.feed(page)
 for prefix in ("product:price","og:price"):
  price=amount(parser.meta.get(prefix+":amount"));currency=parser.meta.get(prefix+":currency","")
  if price is not None and currency.upper()=="NZD":return price,f"NZ${price:.2f}"
 for raw in parser.json_ld:
  for product in json_ld_products(raw):
   offers=product.get("offers",[]);offers=offers if isinstance(offers,list) else [offers]
   for offer in offers:
    if not isinstance(offer,dict):continue
    raw_price=offer.get("price")
    if raw_price in (None,""):raw_price=offer.get("lowPrice")
    price=amount(raw_price)
    if price is not None and str(offer.get("priceCurrency","")).upper()=="NZD":return price,f"NZ${price:.2f}"
 return None,None
def product_availability(page):
 parser=ProductMetadataParser();parser.feed(page)
 for raw in parser.json_ld:
  for product in json_ld_products(raw):
   offers=product.get("offers",[]);offers=offers if isinstance(offers,list) else [offers]
   for offer in offers:
    if isinstance(offer,dict) and offer.get("availability"):
     value=str(offer["availability"]).rsplit("/",1)[-1]
     return value,value.casefold()=="instock"
 for index in range(1,5):
  if parser.meta.get(f"twitter:label{index}","").casefold()=="availability":
   value=parser.meta.get(f"twitter:data{index}","").strip()
   if value:return ("InStock",True) if value.casefold() in {"in stock","instock"} else (value,False)
 return None,None
def product_links(page,base):
 rows=[];by_url={}
 for href,label in re.findall(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',page,re.I|re.S):
  url=urllib.parse.urljoin(base,html.unescape(href));path=urllib.parse.urlparse(url).path
  if allowed(url) and "/product/" in path:
   title=clean(label)
   if url not in by_url:
    by_url[url]={"title":title,"url":url};rows.append(by_url[url])
   elif title and not by_url[url]["title"]:
    by_url[url]["title"]=title
 return rows
def _matches_query(query,item):
 tokens=[tok for tok in re.split(r"[\s\-_/]+",query.casefold()) if tok]
 if not tokens:return False
 haystack=re.sub(r"[\s\-_/]+"," ",(item.get("title","")+" "+item.get("url","")).casefold())
 return all(tok in haystack for tok in tokens)
def search(query,page,max_results,timeout):
 if not query.strip():raise CliError("search query must not be empty",code=2)
 url=BASE+"/?"+urllib.parse.urlencode({"s":query,"post_type":"product","paged":page})
 body,final=get(url,timeout);rows=[x for x in product_links(body,final) if _matches_query(query,x)]
 return {"source":"woocommerce-public-html","source_url":final,"retrieved_at":stamp(),"query":query,"page":page,"limit":max_results,"results":rows[:max_results],"note":"Public aquarium/reptile catalogue snapshot only; product fitment and husbandry are not advice."}
def category(slug,page,max_results,timeout):
 if not re.fullmatch(r"[a-z0-9-]+",slug):raise CliError("category slug must use lowercase letters, numbers and hyphens",code=2)
 url=f"{BASE}/product-category/{slug}/page/{page}/" if page>1 else f"{BASE}/product-category/{slug}/"
 body,final=get(url,timeout);return {"source":"woocommerce-public-html","source_url":final,"retrieved_at":stamp(),"category":slug,"page":page,"limit":max_results,"results":product_links(body,final)[:max_results],"note":"Public catalogue snapshot only; product fitment and husbandry are not advice."}
def detail(value,timeout):
 url=urllib.parse.urljoin(BASE,value) if not value.startswith("http") else value
 if not allowed(url) or "/product/" not in urllib.parse.urlparse(url).path:raise CliError("provide a Legacy Aquatics HTTPS /product/ URL",code=2)
 body,final=get(url,timeout);m=re.search(r'<h1\b[^>]*>(.*?)</h1>',body,re.I|re.S) or re.search(r'<title>(.*?)</title>',body,re.I|re.S);price,price_text=product_price(body);availability,in_stock=product_availability(body)
 meta_parser=ProductMetadataParser();meta_parser.feed(body)
 raw_desc=meta_parser.meta.get("description") or meta_parser.meta.get("og:description")
 description=html.unescape(raw_desc).strip() if raw_desc else None
 return {"source":"woocommerce-public-html","source_url":final,"retrieved_at":stamp(),"product":{"title":clean(m.group(1)) if m else "","url":final,"price_nzd":price,"price_text":price_text,"availability":availability,"in_stock":in_stock,"description":description},"note":"Public product data only; verify aquarium/reptile setup and care with an appropriate expert."}
def emit(data,as_json):
 if as_json:print(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False));return
 for r in data.get("results",[data.get("product")] if data.get("product") else []):print(f"{r.get('title','')} | {r.get('url','')}")
def main():
 ap=argparse.ArgumentParser(description="Read-only Legacy Aquatics NZ public WooCommerce catalogue CLI.");ap.add_argument("--timeout",type=number,default=10,help="network timeout seconds, 1-50 (default: 10)");sub=ap.add_subparsers(dest="cmd",required=True)
 s=sub.add_parser("search",help="search public WooCommerce product results");s.add_argument("query");s.add_argument("--page",type=number,default=1);s.add_argument("--limit",type=number,default=12);s.add_argument("--json",action="store_true")
 c=sub.add_parser("category",help="list public products in a WooCommerce category");c.add_argument("slug");c.add_argument("--page",type=number,default=1);c.add_argument("--limit",type=number,default=12);c.add_argument("--json",action="store_true")
 p=sub.add_parser("product",help="fetch a public product URL");p.add_argument("url");p.add_argument("--json",action="store_true")
 a=ap.parse_args()
 try:data=search(a.query,a.page,a.limit,a.timeout) if a.cmd=="search" else category(a.slug,a.page,a.limit,a.timeout) if a.cmd=="category" else detail(a.url,a.timeout);emit(data,a.json)
 except CliError as e:print(f"legacy-aquatics-nz: {e}",file=sys.stderr);return e.code
 return 0
if __name__=="__main__":raise SystemExit(main())
