#!/usr/bin/env python3
import json, re, subprocess, sys
from pathlib import Path
CLI=Path(__file__).with_name('cli.py')
OUTAGE_RE=re.compile(r'network error|blocked|rate.?limited|timed? out|http (?:403|406|429|451|5\d\d)', re.I)
def run(a): return subprocess.run([sys.executable,str(CLI),*a],capture_output=True,text=True,timeout=45)
def check(n,f,kind='contract'):
 try: f(); print(f'[PASS] {kind} {n}'); return True
 except Exception as e: print(f'[FAIL] {kind} {n}: {e}'); return False
def check_live(n,args,validator):
 try:
  cp=run(args)
 except subprocess.TimeoutExpired:
  print(f'[SKIP] live {n}: network error: timed out'); return True
 if cp.returncode in (4,5) or (cp.returncode!=0 and OUTAGE_RE.search(cp.stderr or '')):
  print(f'[SKIP] live {n}: {(cp.stderr or "").strip()[:160]}'); return True
 if cp.returncode!=0:
  print(f'[FAIL] live {n}: exit {cp.returncode}: {(cp.stderr or cp.stdout).strip()[:160]}'); return False
 try:
  validator(json.loads(cp.stdout)); print(f'[PASS] live {n}'); return True
 except Exception as e:
  print(f'[FAIL] live {n}: {e}'); return False
ok=[]
ok.append(check('help', lambda: subprocess.check_call([sys.executable,str(CLI),'--help'], stdout=subprocess.DEVNULL)))
def fixture_table():
 import importlib.util
 spec=importlib.util.spec_from_file_location('interest_co_nz_cli',CLI); assert spec and spec.loader
 module=importlib.util.module_from_spec(spec); sys.modules[spec.name]=module; spec.loader.exec_module(module)
 parser=module.TableParser(); parser.feed('''<table id="interest_financial_datatable"><tr><th>Institution</th><th>Product</th><th>Variable</th></tr><tr><td><img title="Example Bank"></td><td>Standard</td><td>6.49%</td></tr></table>''')
 assert parser.rows[1][0]['text']=='Example Bank'; assert parser.rows[1][2]['text']=='6.49%'; assert module.num(parser.rows[1][2]['text'])==6.49
 assert module.num('See note 1') is None
ok.append(check('interest.co.nz mortgage table parser',fixture_table,kind='fixture'))
def assert_true(cond):
 if not cond: raise AssertionError('assertion failed')
ok.append(check_live('mortgage rates',['mortgage-rates','--limit','5','--json'],lambda d: (assert_true(bool(d.get('rates'))), assert_true(any(r.get('rates') for r in d['rates'])))))
ok.append(check_live('bank filter',['mortgage-rates','--bank','Westpac','--limit','3','--json'],lambda d: assert_true(bool(d.get('rates')))))
if all(ok): sys.exit(0)
sys.exit(1)
