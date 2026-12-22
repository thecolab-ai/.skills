#!/usr/bin/env python3
import json,subprocess,sys
from pathlib import Path
S=Path(__file__).resolve().parents[1];sys.path.insert(0,str(S.parents[1]/"lib"));from product_recalls import matches_filter,parse_detail,parse_list
F=S/"tests"/"fixtures";rows=parse_list((F/"product-recalls.html").read_text(),"https://www.productsafety.govt.nz/recalls","2026-07-19T00:00:00Z");assert rows[0]["published"].startswith("2026-06-24") and rows[0]["categories"]==["Children's toys"]
detail=parse_detail((F/"product-recall-detail.html").read_text(),rows[0]["source_url"],"2026-07-19T00:00:00Z");assert "sunburn" in detail["hazard"].lower() and "swallowed" in detail["hazard"].lower()
record={**rows[0],**detail}
assert record["supplier"]=="Example Toys Limited."
assert matches_filter(record,"supplier","Example Toys") and not matches_filter(record,"supplier","sunburn")
assert matches_filter(record,"hazard","sunburn") and matches_filter(record,"category","toys")
print("[PASS] fixture Product Safety recall article fields");print("[PASS] contract canonical detail URL and category")
def notice(slug,html):
    """Mark an inline case the way the live site marks its recall pages."""
    head=f'<html><link rel="canonical" href="https://www.productsafety.govt.nz/recalls/{slug}"><body data-pagetype="recallpage">'
    return html.replace("<html><body>",head,1)
tricky_detail=notice("toy-rattle",
    '<html><body><header><h1>Product Safety NZ</h1><nav>Current recalls archive</nav></header>'
    '<main><h1 class="recall__title">Toy Rattle (&lt;3 years&gt;)</h1>'
    '<time datetime="2026-07-10" class="recall__date">10 July 2026</time>'
    '<div class="recall__info--hazard"><div class="inner">Choking risk</div><p>Small parts detach for children &lt;3 years&gt;.</p></div>'
    '<div class="recall__info--whattodo"><div class="step">Stop using immediately</div><p>Return for refund.</p></div>'
    '</main></body></html>'
)
parsed_tricky=parse_detail(tricky_detail,"https://www.productsafety.govt.nz/recalls/toy-rattle","2026-07-19T00:00:00Z")
assert parsed_tricky["title"]=="Toy Rattle (<3 years>)"
assert parsed_tricky["published"]=="2026-07-10"
assert parsed_tricky["active"] is None
assert "Small parts detach for children <3 years>." in parsed_tricky["hazard"]
assert "Return for refund." in parsed_tricky["remedy"]
assert not matches_filter(parsed_tricky,"supplier","none")
assert not matches_filter(parsed_tricky,"search","retrieved_at")
assert not matches_filter(parsed_tricky,"search","productsafety")
assert matches_filter(parsed_tricky,"search","rattle")
dotdot=subprocess.run([sys.executable,str(S/"scripts"/"cli.py"),"recall","..","--json"],capture_output=True,text=True,timeout=10)
assert dotdot.returncode==2 and "invalid_input" in dotdot.stderr
print("[PASS] fixture detail nested divs, datetime attr, escaped brackets, filter scoping, and path validation")
nested_chrome_detail=notice("active-kettle",
    '<html><body>'
    '<header><nav><a href="/recalls">Recalls</a></nav><div class="notice">This recall is closed</div></header>'
    '<main><h1 class="recall__title">Active Kettle</h1><div class="recall__date">10 July 2026</div><p>This is an active recall.</p><div class="recall__info recall__info--hazard"><p>Burn risk.</p></div><div class="recall__info recall__info--whattodo"><p>Stop using it.</p></div></main>'
    '<footer><aside>Archive</aside><p>Recall has been withdrawn</p></footer>'
    '</body></html>'
)
parsed_nested_chrome=parse_detail(nested_chrome_detail,"https://www.productsafety.govt.nz/recalls/active-kettle","2026-07-19T00:00:00Z")
assert parsed_nested_chrome["status"]=="active" and parsed_nested_chrome["active"] is True, parsed_nested_chrome
closed_body_detail=notice("closed-heater",
    '<html><body>'
    '<header><header>Inner</header><p>Active recall banner</p></header>'
    '<main><h1 class="recall__title">Closed Heater</h1><div class="recall__date">10 July 2026</div><p>This recall has been closed.</p><div class="recall__info recall__info--hazard"><p>Burn risk.</p></div><div class="recall__info recall__info--whattodo"><p>Stop using it.</p></div></main>'
    '</body></html>'
)
parsed_closed_body=parse_detail(closed_body_detail,"https://www.productsafety.govt.nz/recalls/closed-heater","2026-07-19T00:00:00Z")
assert parsed_closed_body["status"]=="closed" and parsed_closed_body["active"] is False, parsed_closed_body
print("[PASS] fixture nested header/nav/footer chrome does not leak status text into body scan")
r=subprocess.run([sys.executable,str(S/"scripts"/"cli.py"),"latest","--limit","2","--json"],capture_output=True,text=True,timeout=45)
if r.returncode==0:assert json.loads(r.stdout)["data"];print("[PASS] live Product Safety recall listing")
elif r.returncode in {4,5}:print(f"[SKIP] network Product Safety unavailable: {r.stderr.strip()}")
else:print(r.stderr,file=sys.stderr);raise SystemExit(1)
r=subprocess.run([sys.executable,str(S/"scripts"/"cli.py"),"search","heater","--limit","1","--json"],capture_output=True,text=True,timeout=60)
if r.returncode==0:
    coverage=json.loads(r.stdout)["query"]["coverage"]
    assert coverage["site_total"]>12 and coverage["listed"]==coverage["site_total"],coverage
    print("[PASS] live Product Safety site search reads every page")
elif r.returncode in {4,5}:print(f"[SKIP] network Product Safety unavailable: {r.stderr.strip()}")
else:print(r.stderr,file=sys.stderr);raise SystemExit(1)
