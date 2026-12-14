#!/usr/bin/env python3
from __future__ import annotations
import argparse,html,json,math,pathlib,re,sys
from html.parser import HTMLParser
from typing import Any
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
URL='https://www.interest.co.nz/borrowing'
UA='Mozilla/5.0'
ALLOWED_HOSTS=('www.interest.co.nz',)
TERMS=['variable_floating','6_months','1_year','2_years','3_years','4_years','5_years']
RATE_CELL_RE=re.compile(
    r'^\s*(\d{1,2}(?:\.\d+)?)\s*(?:%\s*)?(?:p\.?a\.?\s*)?(?:[*†‡#]+\s*\d{0,2}|[\u00b9\u00b2\u00b3\u2070-\u2079]+|\(\d+\)|\[\d+\])?\s*$',
    re.I,
)
# Inline footnote markup inside a cell (e.g. <td>4.99<sup>1</sup></td>). Its text is kept out of
# the cell's own text so a footnote number never merges into the value, but kept in the raw text.
FOOTNOTE_TAGS=('sup','sub')
def die(m,c=1): print(f'interest-co-nz: {m}',file=sys.stderr); raise SystemExit(c)
class TableParser(HTMLParser):
 def __init__(self):
  super().__init__(); self.in_table=False; self.found_table=False; self.table_depth=0
  self.in_cell=False; self.cell_tag=''; self.buf=[]; self.raw_buf=[]; self.note_depth=0; self.row=[]; self.rows=[]
  self.current_inst=''; self.current_product=''; self.current_alt=''; self.current_href=''
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='table':
   if self.in_table: self.table_depth+=1
   elif a.get('id')=='interest_financial_datatable': self.in_table=True; self.found_table=True; self.table_depth=1
  if self.in_table and tag=='tr': self.row=[]
  if self.in_table and tag in ('td','th'): self.in_cell=True; self.cell_tag=tag; self.buf=[]; self.raw_buf=[]; self.note_depth=0; self.current_alt=''; self.current_href=''
  if self.in_cell and tag in FOOTNOTE_TAGS: self.note_depth+=1
  if self.in_cell and tag=='img' and not self.current_alt: self.current_alt=a.get('title','') or a.get('alt','')
  if self.in_cell and tag=='a' and a.get('href') and not self.current_href: self.current_href=a.get('href')
 def handle_data(self,d):
  if self.in_cell:
   self.raw_buf.append(d)
   if not self.note_depth: self.buf.append(d)
 def handle_endtag(self,tag):
  if self.in_cell and tag in FOOTNOTE_TAGS and self.note_depth: self.note_depth-=1; return
  if self.in_table and tag in ('td','th') and self.in_cell:
   text=' '.join(html.unescape(' '.join(self.buf)).split()) or self.current_alt
   raw=' '.join(html.unescape(' '.join(self.raw_buf)).split()) or self.current_alt
   self.row.append({'text':text,'raw':raw,'tag':self.cell_tag,'href':self.current_href})
   self.in_cell=False; self.note_depth=0
  elif self.in_table and tag=='tr':
   if self.row: self.rows.append(self.row)
  elif self.in_table and tag=='table':
   self.table_depth-=1
   if self.table_depth<=0: self.in_table=False; self.table_depth=0
def fetch():
 try: return nzfetch.fetch_text(URL, timeout=30, allowed_hosts=ALLOWED_HOSTS)  # direct → rotating proxy on a block
 except nzfetch.RateLimited as e: die(f'network error: rate_limited: {e}', 4)
 except nzfetch.Blocked as e: die(f'network error: {e}', 4)
 except nzfetch.FetchError as e: die(f'network error: {e}', 5)
def num(s):
 s=(s or '').strip()
 if not s: return None
 m=RATE_CELL_RE.fullmatch(s)
 if not m: return None
 val=float(m.group(1))
 return val if math.isfinite(val) else None
def header_term(label: str) -> str | None:
 t=re.sub(r'\s+',' ',(label or '').strip().lower())
 if not t: return None
 if 'variable' in t or 'floating' in t: return 'variable_floating'
 m=re.fullmatch(r'(\d+)\s*(month|months|mth|mths|year|years|yr|yrs)',t)
 if m:
  n=int(m.group(1))
  unit='months' if m.group(2).startswith('m') else ('year' if n==1 else 'years')
  return f'{n}_{unit}'
 return None
def parse_header_map(row: list[dict[str, Any]]) -> tuple[int, int, list[tuple[int, str]]] | None:
 texts=[c['text'].strip().lower() for c in row]
 is_header=all(c.get('tag')=='th' for c in row) or (bool(texts) and texts[0] in ('institution','bank','lender'))
 if not is_header: return None
 inst_col=0; prod_col=1; term_cols: list[tuple[int, str]]=[]
 for i,t in enumerate(texts):
  if t in ('institution','bank','lender'): inst_col=i
  elif t in ('product','loan','type'): prod_col=i
  else:
   term=header_term(t)
   if term: term_cols.append((i,term))
 return (inst_col,prod_col,term_cols)
def parse_rows():
 p=TableParser(); p.feed(fetch())
 if not p.found_table:
  die('schema error: mortgage rate table #interest_financial_datatable not found', 6)
 rows=[]; current_bank=''; current_link=''; current_product=''
 header_map: tuple[int, int, list[tuple[int, str]]] | None=None
 for r in p.rows:
  texts=[c['text'] for c in r]
  if not texts: continue
  maybe_header=parse_header_map(r)
  if maybe_header is not None:
   if not maybe_header[2]:
    die('schema error: mortgage rate table header has no recognised rate term columns', 6)
   header_map=maybe_header
   continue
  if header_map is None:
   die('schema error: mortgage rate table missing header row before data', 6)
  inst_col,prod_col,term_cols=header_map
  # special line with colspan normally parsed as blank bank/product + combined text
  if len(texts)<=3 and any('=' in t for t in texts):
   line=' '.join(t for t in texts if t)
   if rows: rows[-1].setdefault('special_lines',[]).append(line)
   continue
  inst_text=texts[inst_col] if inst_col<len(texts) else ''
  prod_text=texts[prod_col] if prod_col<len(texts) else ''
  bank=inst_text or current_bank
  link=next((c.get('href') for c in r if c.get('href')), '') or current_link
  product=prod_text or current_product
  if inst_text: current_bank=bank; current_link=link
  if prod_text: current_product=product
  rates={term:None for term in TERMS}
  raw_values={term:'' for term in TERMS}
  for idx,term in term_cols:
   val=texts[idx] if idx<len(texts) else ''
   raw_values[term]=r[idx].get('raw',val) if idx<len(r) else ''
   rates[term]=num(val)
  row={'institution':bank,'product':product,'url':link,'rates':rates,'raw_values':raw_values,'special_lines':[]}
  if bank and product and any(v is not None for v in row['rates'].values()): rows.append(row)
 if not rows:
  die('schema error: mortgage rate table contained no parseable rate rows', 6)
 return rows
def out(d,j):
 if j: print(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False)); return
 print(f"interest.co.nz mortgage rates: {len(d['rates'])} rows shown")
 for r in d['rates']:
  rates=' | '.join(f"{k.replace('_',' ')} {v:.2f}%" for k,v in r['rates'].items() if v is not None)
  extra=('; '+', '.join(r.get('special_lines') or [])) if r.get('special_lines') else ''
  print(f"- {r['institution']} — {r['product']}: {rates}{extra}")
def cmd_mortgage(a):
 rows=parse_rows()
 if a.bank: rows=[r for r in rows if a.bank.lower() in r['institution'].lower()]
 if a.product: rows=[r for r in rows if a.product.lower() in r['product'].lower()]
 if a.specials_only: rows=[r for r in rows if 'special' in r['product'].lower() or r.get('special_lines')]
 out({'kind':'mortgage-rates','source':'interest-co-nz','source_url':URL,'bank':a.bank,'product':a.product,'rates':rows[:a.limit]},a.json)
def main():
 p=argparse.ArgumentParser(description='Parse interest.co.nz mortgage rates')
 sub=p.add_subparsers(dest='cmd',required=True)
 s=sub.add_parser('mortgage-rates'); s.add_argument('--bank'); s.add_argument('--product'); s.add_argument('--specials-only',action='store_true'); s.add_argument('--limit',type=int,default=30); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_mortgage)
 a=p.parse_args(); a.func(a)
if __name__=='__main__': main()
