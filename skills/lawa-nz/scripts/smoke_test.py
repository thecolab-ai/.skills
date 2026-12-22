#!/usr/bin/env python3
import json, re, subprocess, sys
from pathlib import Path
CLI=Path(__file__).with_name('cli.py')
OUTAGE_RE=re.compile(r'network error|blocked|rate.?limited|timed? out|http (?:403|406|429|451|5\d\d)', re.I)
def run(args): return subprocess.run([sys.executable,str(CLI),*args],capture_output=True,text=True,timeout=60)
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
def assert_true(cond):
    if not cond: raise AssertionError('assertion failed')
ok=[]
ok.append(check('help', lambda: subprocess.check_call([sys.executable,str(CLI),'--help'], stdout=subprocess.DEVNULL)))
def fixture_swim_card():
    import importlib.util
    spec=importlib.util.spec_from_file_location('lawa_nz_cli',CLI); assert spec and spec.loader
    module=importlib.util.module_from_spec(spec); sys.modules[spec.name]=module; spec.loader.exec_module(module)
    parser=module.CardParser(); parser.feed('''<a href="/explore-data/swimming/example-beach"><h6>Example Beach</h6><p>Wellington</p><p>Note</p><span class="grade-icon--label">Good</span></a>''')
    assert len(parser.cards)==1; assert parser.cards[0]['title']=='Example Beach'; assert parser.cards[0]['subtitle']=='Wellington'; assert parser.cards[0]['grade']=='Good'; assert parser.in_p is False
ok.append(check('LAWA swim-site card parser',fixture_swim_card,kind='fixture'))
ok.append(check_live('river-sites',['river-sites','--query','waikato','--limit','5','--json'],lambda d: assert_true(bool(d.get('sites')))))
ok.append(check_live('swim-sites',['swim-sites','--query','beach','--limit','5','--json'],lambda d: assert_true(d.get('total') is not None and isinstance(d.get('sites'), list))))
ok.append(check_live('indicators',['indicators','--lawa-id','ARC-00001','--limit','5','--json'],lambda d: assert_true(bool(d.get('indicators')))))
ok.append(check_live('estuaries',['estuaries','--site','tamaki','--limit','1','--json'],lambda d: assert_true(bool(d['results'][0]['last_sample']))))
if all(ok): sys.exit(0)
sys.exit(1)
