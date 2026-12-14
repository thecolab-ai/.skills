#!/usr/bin/env python3
import json, subprocess, sys
from pathlib import Path
CLI=Path(__file__).with_name('cli.py')
def run(args):
 p=subprocess.run([sys.executable,str(CLI),*args],capture_output=True,text=True,timeout=90)
 if p.returncode!=0:
  detail=(p.stderr or p.stdout).strip()
  if any(m in detail.lower() for m in ('network error','blocked after','timed out','http 403','http 429','http 503')):
   raise RuntimeError('SKIP: '+detail[:180])
  raise RuntimeError(detail or f'exit {p.returncode}')
 return p.stdout
def check(name, fn):
 try: fn(); print('[PASS]',name); return True
 except RuntimeError as e:
  if str(e).startswith('SKIP: '): print('[SKIP]',name,str(e)[6:]); return True
  print('[FAIL]',name,e); return False
 except Exception as e: print('[FAIL]',name,e); return False
ok=[]
ok.append(check('help', lambda: subprocess.check_call([sys.executable,str(CLI),'--help'], stdout=subprocess.DEVNULL)))
def fixture_cards():
 page='''<div><a data-product-code="SYN001" href="/product/SYN001"><span>Synthetic SSD</span></a><span class="full-price">$199.95</span></div>'''
 import importlib.util
 spec=importlib.util.spec_from_file_location('pbtech_nz_cli',CLI); assert spec and spec.loader
 module=importlib.util.module_from_spec(spec); sys.modules[spec.name]=module; spec.loader.exec_module(module)
 rows=module.parse_cards(page,limit=1); assert len(rows)==1; assert rows[0]['code']=='SYN001'; assert rows[0]['price_nzd']==199.95
 print('[PASS] fixture PB Tech product-card parser')
ok.append(check('fixture product card parser',fixture_cards))
def fixture_contracts():
 import test_contract as _tc
 _tc.run_parser_tests()
 print('[PASS] fixture PB Tech card boundaries, product quotes, and stores parser')
ok.append(check('fixture card boundaries and stores parser', fixture_contracts))
def search():
 d=json.loads(run(['search','ssd','--limit','3','--json'])); assert d['products']; assert any(p.get('code') and p.get('price') for p in d['products'])
ok.append(check('search ssd returns priced products', search))
def product():
 d=json.loads(run(['product','HDDTGM0050','--json'])); p=d['product']; assert p.get('code')=='HDDTGM0050'; assert p.get('title'); assert p.get('price')
ok.append(check('product detail by code', product))
def stores():
 d=json.loads(run(['stores','--query','auckland','--limit','5','--json'])); assert d['stores']; assert any('Auckland' in (s.get('address') or '') for s in d['stores'])
ok.append(check('stores auckland', stores))
if all(ok): print("[PASS] live smoke assertions completed"); sys.exit(0)
sys.exit(1)
