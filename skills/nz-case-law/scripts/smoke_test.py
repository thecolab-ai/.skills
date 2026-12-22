#!/usr/bin/env python3
import json,subprocess,sys
from pathlib import Path
S=Path(__file__).resolve().parents[1];sys.path.insert(0,str(S.parents[1]/"lib"))
from court_judgments import judge_match_evidence, parse_case_page, parse_judgments, parse_search_results, text_matches_query  # noqa: E402
rows=parse_judgments((S/"tests/fixtures/judgments.html").read_text(),"https://www.courtsofnz.govt.nz/judgments/high-court","2026-07-19T00:00:00Z","NZHC")
assert len(rows)==2 and rows[0]["citation"]=="[2026] NZHC 2040" and rows[0]["date"]=="2026-07-16" and rows[0]["document_url"].endswith("2026-NZHC-2040.pdf")
assert rows[0]["judges"]=="Palmer J" and parse_judgments("<p>No results found</p>","https://www.courtsofnz.govt.nz/judgments/high-court","2026-07-19T00:00:00Z","NZHC",allow_empty=True)==[]
search_url="https://www.courtsofnz.govt.nz/search/SearchForm?Search=Cooke"
hits=parse_search_results((S/"tests/fixtures/search-results.html").read_text(),search_url,"2026-07-19T00:00:00Z","Cooke")
assert len(hits)==1 and hits[0]["citation"]=="[2025] NZCA 650" and hits[0]["search_match_basis"].startswith("official Courts")
detail=parse_case_page((S/"tests/fixtures/case-page.html").read_text(),hits[0]["case_page_url"],"2026-07-19T00:00:00Z")
assert detail["date"]=="2025-12-10" and detail["document_url"].endswith("2025-NZCA-650.pdf") and detail["judges"] is None
assert text_matches_query(detail["summary"],"trade marks") and not text_matches_query(detail["summary"],"Zuru astronaut")
assert "Cooke J" in judge_match_evidence(detail["summary"],"Cooke") and judge_match_evidence(detail["summary"],"Zuru") is None
try:
 parse_search_results("<html>scheduled maintenance</html>",search_url,"2026-07-19T00:00:00Z","Cooke")
 raise AssertionError("maintenance HTML must fail closed")
except ValueError:pass
print("[PASS] fixture court case name, citation, date, summary and PDF provenance")
print("[PASS] fixture canonical search filtering, schema failure and judge-context provenance")
# Regression: judgment prose mentioning "access denied", empty Judge row not leaking Summary,
# HTML-escaped PDF href, and sibling div after case__summary not leaking into summary
tricky_judgments=(
    '<div class="judgments"><div class="judgment">'
    '<div class="judgment__row"><div class="judgment__label"><span class="judgment__text">Case name</span></div>'
    '<div class="judgment__content"><a href="/assets/cases/2026/2026-NZHC-999.pdf?v=1&amp;dl=1"><span class="judgment__text">Smith v Council</span></a></div></div>'
    '<div class="judgment__row"><div class="judgment__label"><span class="judgment__text">Case number</span></div>'
    '<div class="judgment__content"><span class="judgment__text">[2026] NZHC 999</span></div></div>'
    '<div class="judgment__row"><div class="judgment__label"><span class="judgment__text">Date of Judgment</span></div>'
    '<div class="judgment__content"><span class="judgment__text">18 July 2026</span></div></div>'
    '<div class="judgment__row"><div class="judgment__label"><span class="judgment__text">Judge</span></div>'
    '<div class="judgment__content"></div></div>'
    '<div class="judgment__row"><div class="judgment__label"><span class="judgment__text">Summary</span></div>'
    '<div class="judgment__content"><span class="judgment__text">Property dispute where road access denied to landlocked lot.</span></div></div>'
    '</div></div>'
)
tricky_rows=parse_judgments(tricky_judgments,"https://www.courtsofnz.govt.nz/judgments/high-court","2026-07-19T00:00:00Z","NZHC")
assert len(tricky_rows)==1 and tricky_rows[0]["judges"] is None
assert "access denied" in tricky_rows[0]["summary"]
assert tricky_rows[0]["document_url"]=="https://www.courtsofnz.govt.nz/assets/cases/2026/2026-NZHC-999.pdf?v=1&dl=1"
tricky_case=(
    '<!doctype html><html><head><title>Case</title></head><body>'
    '<h1 class="case__title">Smith v Council - [2026] NZHC 999</h1>'
    '<div class="case__details">'
    '<p class="case__date">18 July 2026</p>'
    '<p class="case__decision"><a href="/assets/cases/2026/2026-NZHC-999.pdf">PDF</a></p>'
    '<div class="case__summary"><p>Landlocked land: access denied under easement.</p></div>'
    '<div class="case__meta">UNRELATED SIBLING META</div>'
    '</div></body></html>'
)
tricky_detail=parse_case_page(tricky_case,"https://www.courtsofnz.govt.nz/cases/smith-v-council","2026-07-19T00:00:00Z")
assert "access denied" in tricky_detail["summary"] and "UNRELATED SIBLING META" not in tricky_detail["summary"]
try:
 parse_judgments("<html><head><title>Access Denied</title></head><body>Blocked</body></html>","https://www.courtsofnz.govt.nz/judgments/high-court","2026-07-19T00:00:00Z","NZHC")
 raise AssertionError("real Access Denied challenge page must still fail closed")
except ValueError:pass
blank_q=subprocess.run([sys.executable,str(S/"scripts/cli.py"),"search","   ","--json"],capture_output=True,text=True,timeout=10)
assert blank_q.returncode==2 and "invalid_input" in blank_q.stderr
print("[PASS] fixture judgment access-denied prose, field/summary boundaries, PDF unescape, and blank query validation")
run=subprocess.run([sys.executable,str(S/"scripts/cli.py"),"recent","--court","NZSC","--limit","2","--json"],capture_output=True,text=True,timeout=45)
if run.returncode==0:
 p=json.loads(run.stdout);assert p["data"] and all(r["case_name"]!="Case number" for r in p["data"]);print("[PASS] live Supreme Court case names")
elif run.returncode in {4,5}:print(f"[SKIP] Courts source blocked/unavailable: {run.stderr.strip()}")
else:print(run.stderr,file=sys.stderr);raise SystemExit(1)
run=subprocess.run([sys.executable,str(S/"scripts/cli.py"),"recent","--court","NZHC","--limit","2","--json"],capture_output=True,text=True,timeout=45)
if run.returncode==0:
 p=json.loads(run.stdout);assert p["data"] and all(r["court"]=="NZHC" for r in p["data"]);print("[PASS] live official High Court public-interest judgments")
elif run.returncode in {4,5}:print(f"[SKIP] Courts source blocked/unavailable: {run.stderr.strip()}")
else:print(run.stderr,file=sys.stderr);raise SystemExit(1)
