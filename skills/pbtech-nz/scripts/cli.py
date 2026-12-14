#!/usr/bin/env python3
from __future__ import annotations
import argparse, html, json, math, re, sys, urllib.parse, urllib.request, urllib.error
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
 except nzfetch.Blocked as e: die(f'blocked fetching {url}: {e}',4)
 except nzfetch.FetchError as e: die(f'failed fetching {url}: {e}',5)
def clean(s): return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s or ''))).strip()
def abs_url(href):
 if not href: return None
 return href if href.startswith('http') else BASE+'/'+href.lstrip('/')
def price_from(block):
 """Current (GST-inclusive) price in a fragment; struck-out was-prices are skipped."""
 indexer=_CardDomIndexer(block); indexer.feed(block); indexer.close(); indexer.finalize()
 return indexer.price_in(None)
def numeric_price(p):
 if not p: return None
 m=re.search(r'([0-9][0-9,]*(?:\.\d+)?)',p)
 return float(m.group(1).replace(',','')) if m else None
def safe_float(value):
 try: number=float(value)
 except (TypeError, ValueError): return None
 # float() accepts "NaN"/"Infinity"; neither is a coordinate nor valid JSON.
 return number if math.isfinite(number) else None
def positive_int(value):
 try: n=int(value)
 except ValueError as e: raise argparse.ArgumentTypeError('must be a positive integer') from e
 if n<=0: raise argparse.ArgumentTypeError('must be a positive integer')
 return n
VOID_TAGS=frozenset({'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'})
CARD_CLASSES = {"item", "product-card", "product-item", "product-list-item"}
CARD_CONTAINERS = {"article", "div", "li"}
# Markup excluded from a card's price text, and whose product links are not
# results (a recommendation inside an aside is not a search result). A card's own
# <header>/<footer> holds its title or price, so those count as part of the card.
CARD_CHROME = {"aside", "nav", "script", "style", "template"}
# The container walk never climbs past these: they hold the page, not one card.
CARD_BOUNDARY = {"html", "body", "main"}
RESULTS_CLASSES = {"results", "products-grid", "product-grid", "search-results"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
# A sibling block with one of these classes is a promotion, not part of a card.
PROMO_CLASS = re.compile(r"cross-?sell|up-?sell|recommend|related|delivery|sponsor|advert|promo-block|offers?$", re.I)
# Was/RRP prices: inside <del>/<s>/<strike>, struck through, or a was/old/rrp class.
WAS_TAGS = {"del", "s", "strike"}
WAS_CLASS = re.compile(r"(?:^|[-_])(?:was|old|rrp|strike|strikethrough|crossed|before|original|line-through)(?:$|[-_])", re.I)
PRICE_AMOUNT = re.compile(r"^\$[0-9,]+(?:\.\d{2})?$")
# A regular-price wrapper is the current price unless the card also shows a separate sale price.
REGULAR_CLASS = re.compile(r"(?:^|[-_])regular(?:$|[-_])", re.I)
# GST-exclusive price wrappers (PB Tech's "gex", or ex-gst/excl-gst classes).
EX_GST_CLASS = re.compile(r"^gex$|(?:^|[-_])ex(?:cl)?-?gst(?:$|[-_])", re.I)


def _classes(node):
    return (node.attrs.get("class") or "").split()


def _is_chrome(node):
    classes = _classes(node)
    return node.tag in CARD_CHROME or node.attrs.get("role") == "banner" or "banner" in classes


class _CardNode:
    def __init__(self, tag, start, content_start, attrs, parent):
        self.tag = tag
        self.start = start
        self.content_start = content_start
        self.end = None
        self.content_end = None
        self.attrs = dict(attrs)
        self.parent = parent
        self.children = []
        self.codes = set()
        self.has_heading = False
        if parent is not None:
            parent.children.append(self)


class _CardDomIndexer(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.line_starts = [0, *(match.end() for match in re.finditer(r"\n", page))]
        self.stack = []
        self.anchors = []
        self.chrome = []
        self.prices = []

    def _offset(self):
        lineno, col = self.getpos()
        return self.line_starts[lineno - 1] + col

    def handle_starttag(self, tag, attrs):
        start = self._offset()
        content_start = start + len(self.get_starttag_text())
        parent = self.stack[-1] if self.stack else None
        node = _CardNode(tag, start, content_start, attrs, parent)
        in_chrome = any(_is_chrome(open_node) for open_node in self.stack)
        code = node.attrs.get("data-product-code")
        if tag == "a" and code and not in_chrome:
            self.anchors.append(node)
            current = node
            while current is not None:
                current.codes.add(code)
                current = current.parent
        if tag in HEADINGS:
            current = parent
            while current is not None:
                current.has_heading = True
                current = current.parent
        classes = _classes(node)
        if tag == "span" and ({"full-price", "price-dollar", "price-cents"} & set(classes)
                              or any("full-price" in c for c in classes)):
            self.prices.append(node)
        if tag not in VOID_TAGS:
            if _is_chrome(node):
                self.chrome.append(node)
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self._close_node(self.stack.pop(), self._offset() + len(self.get_starttag_text()))

    def handle_endtag(self, tag):
        start = self._offset()
        end = self.page.index(">", start) + 1 if ">" in self.page[start:] else len(self.page)
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].tag == tag:
                while len(self.stack) - 1 > i:
                    self._close_node(self.stack.pop(), start)
                self._close_node(self.stack.pop(), start, end)
                break

    @staticmethod
    def _close_node(node, content_end, end=None):
        node.content_end = content_end
        node.end = end if end is not None else content_end

    def finalize(self):
        while self.stack:
            self._close_node(self.stack.pop(), len(self.page))

    def _text(self, node):
        return clean(self.page[node.content_start:node.content_end])

    @staticmethod
    def _is_was(node):
        return node.tag in WAS_TAGS or any(WAS_CLASS.search(c) for c in _classes(node)) \
            or "line-through" in (node.attrs.get("style") or "")

    def _price_text(self, node):
        """A price span's text without any struck/was markup nested inside it."""
        cuts, pending = [], list(node.children)
        while pending:
            child = pending.pop()
            if self._is_was(child):
                cuts.append((child.start, child.end or node.content_end))
            else:
                pending.extend(child.children)
        text, pos = [], node.content_start
        for start, end in sorted(cuts):
            if start >= pos:
                text.append(self.page[pos:start])
                pos = max(pos, end)
        text.append(self.page[pos:node.content_end])
        return clean(" ".join(text))

    def price_in(self, card, excluded=()):
        """The current price among this card's price spans.

        A span counts only if no element between it and the card is chrome or an
        excluded (foreign) branch, and it is not a was/RRP price. GST-inclusive
        ginc full prices win, then other full prices, then split dollar/cents.
        """
        lo, hi = (card.start, card.end) if card is not None else (0, len(self.page))
        usable = []
        for node in self.prices:
            if not (lo <= node.start < hi) or node is card:
                continue
            in_ginc = was = blocked = regular = ex_gst = False
            current = node
            while current is not None and current is not card:
                classes = _classes(current)
                if current is not node and (_is_chrome(current) or current in excluded):
                    blocked = True
                    break
                if self._is_was(current):
                    was = True
                if any(REGULAR_CLASS.search(c) for c in classes):
                    regular = True
                if "ginc" in classes:
                    in_ginc = True
                if any(EX_GST_CLASS.search(c) for c in classes):
                    ex_gst = True
                current = current.parent
            if not blocked and not was:
                usable.append((node, in_ginc, regular, ex_gst))
        # An explicit sale price beats the regular-price wrapper, but only a sale
        # slot that yields a GST-inclusive-or-unmarked amount. A placeholder ("—")
        # or ex-GST sale slot falls back to main's order over every usable span,
        # so it never hides a usable regular price.
        sale = [(node, in_ginc) for node, in_ginc, regular, ex_gst in usable if not regular and not ex_gst]
        return self._select(sale) or self._select([(node, in_ginc) for node, in_ginc, _r, _x in usable])

    def _select(self, usable):
        """GST-inclusive ginc full prices win, then other full prices, then split dollar/cents."""
        for node, in_ginc in usable:
            text = self._price_text(node)
            if in_ginc and any("full-price" in c for c in _classes(node)) and re.search(r"\d", text):
                return text
        for node, _in_ginc in usable:
            text = self._price_text(node)
            if "price-dollar" not in _classes(node) and "price-cents" not in _classes(node) and PRICE_AMOUNT.match(text):
                return text
        for index, (node, _in_ginc) in enumerate(usable):
            if "price-dollar" in _classes(node) and index + 1 < len(usable):
                cents = usable[index + 1][0]
                dollars, cents_text = self._price_text(node), self._price_text(cents)
                if "price-cents" in _classes(cents) and cents.parent is node.parent \
                        and re.fullmatch(r"\$[0-9,]+", dollars) and re.fullmatch(r"\.[0-9]{2}", cents_text):
                    return dollars + cents_text
        return None

    def foreign_branches(self, container, anchor):
        """Children of an unmarked container that are separate blocks, not card parts.

        A sibling branch with no product link of its own that carries its own
        heading ("Delivery offers") or a promotion class is a promo/cross-sell
        block; its price never belongs to the product beside it.
        """
        foreign = []
        for child in container.children:
            if child.codes or child.start <= anchor.start < (child.end or len(self.page)):
                continue
            if child.has_heading or child.tag in HEADINGS or any(PROMO_CLASS.search(c) for c in _classes(child)):
                foreign.append(child)
        return foreign


def _card_for_anchor(anchor, code, indexer):
    """Return (card container, excluded branches) for a product anchor.

    Candidates are the anchor's ancestors that hold no other product's links,
    up to a page-level boundary or results wrapper. A container marked with a
    card class wins, and an <article> is a self-contained item the walk never
    leaves. Otherwise the innermost candidate whose own markup (minus chrome
    and sibling promo blocks) carries a price, so a title and price in sibling
    divs share the card. Without any price the innermost candidate is used.
    """
    candidates = []
    current = anchor.parent
    while current is not None and current.codes == {code}:
        classes = _classes(current)
        if current.tag in CARD_BOUNDARY or RESULTS_CLASSES.intersection(classes):
            break
        if _is_chrome(current):
            break
        if CARD_CLASSES.intersection(classes) and current.tag in CARD_CONTAINERS | {"section"}:
            return current, ()
        if current.tag in CARD_CONTAINERS:
            candidates.append(current)
        if current.tag == "article" or current.attrs.get("role") == "article":
            break
        current = current.parent
    for candidate in candidates:
        excluded = tuple(indexer.foreign_branches(candidate, anchor))
        if indexer.price_in(candidate, excluded):
            return candidate, excluded
    return (candidates[0], tuple(indexer.foreign_branches(candidates[0], anchor))) if candidates else (None, ())


def parse_cards(page, limit=20):
 if limit<=0: return []
 items=[]; seen=set()
 indexer = _CardDomIndexer(page)
 indexer.feed(page)
 indexer.close()
 indexer.finalize()
 for anchor in indexer.anchors:
  code = anchor.attrs["data-product-code"]
  if code in seen:
   continue
  title = clean(page[anchor.content_start:anchor.content_end]) or clean(anchor.attrs.get("title"))
  if len(title) < 4:
   continue
  seen.add(code)
  card, excluded = _card_for_anchor(anchor, code, indexer)
  card = card or anchor
  block = page[card.start:card.end]
  href = anchor.attrs.get("href") or ""
  if not re.search(r"/product/" + re.escape(code) + r"(?:[/#?]|$)", "/" + href.lstrip("/"), re.I):
   href = f"/product/{code}"
  subtitle=''
  hm=re.search(r'<h3[^>]*class="[^"]*np_title[^"]*"[^>]*>(.*?)</h3>', block, re.S|re.I)
  if hm: subtitle=clean(hm.group(1))
  img=re.search(r'<img[^>]+class="[^"]*product-image-thumb[^"]*"[^>]+src=["\']([^"\']+)', block, re.S|re.I)
  stock=re.search(r'<div[^>]+class="[^"]*js-stock-info[^"]*"([^>]*)>(.*?)</div>\s*</div>', block, re.S|re.I)
  attrs=stock.group(1) if stock else ''
  pb_stock=re.search(r'data-stock-pb=["\']([^"\']*)',attrs)
  other_stock=re.search(r'data-stock-other=["\']([^"\']*)',attrs)
  stock_text=clean(stock.group(2)) if stock else None
  price=indexer.price_in(card, excluded)
  items.append({'code':code,'title':title,'subtitle':subtitle or None,'price':price,'price_nzd':numeric_price(price),'url':abs_url(href),'image':img.group(1) if img else None,'stock_pb':pb_stock.group(1) if pb_stock else None,'stock_other':other_stock.group(1) if other_stock else None,'stock_text':stock_text})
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
 if as_json: print(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)); return
 if data['kind']=='search':
  print(f"PB Tech products for {data['query']!r}: {len(data['products'])} shown")
  for p in data['products']: print(f"- {p['code']} {p['title']} — {p.get('price') or 'price n/a'} — {p.get('stock_text') or ''} {p['url']}")
 elif data['kind']=='product':
  p=data['product']; print(f"{p.get('code')}: {p.get('title')} — {p.get('price') or 'price n/a'}"); print(p.get('url'))
  if p.get('stock_text'): print('Stock:',p['stock_text'])
 elif data['kind']=='stores':
  print(f"PB Tech stores: {len(data['stores'])} shown")
  for s in data['stores']: print(f"- {s['name']}: {s['address']} {s.get('phone') or ''} {s.get('url') or ''}")
ZERO_RESULTS=re.compile(r"\b(?:no|0|zero)\s+(?:search\s+)?(?:results|products|matches)\b|did not match any|(?:could\s*n[o']?t|unable to)\s+find any",re.I)
def cmd_search(a):
 page,url=fetch(BASE+'/search?'+urllib.parse.urlencode({'sf':a.query}))
 products=parse_cards(page,a.limit)
 if not products and not ZERO_RESULTS.search(clean(page)):
  # An HTTP 200 maintenance/error page or a changed layout must not read as an
  # honest empty search; only an explicit zero-results message does.
  die(f'source schema changed: PB Tech search page for {a.query!r} had no product cards and no zero-results message',6)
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
