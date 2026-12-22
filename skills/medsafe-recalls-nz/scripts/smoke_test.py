#!/usr/bin/env python3
import importlib.util,json,subprocess,sys
from pathlib import Path
S=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(S/"scripts")); from medsafe_recalls import parse_results,parse_detail
F=S/"tests"/"fixtures"; at="2026-07-19T00:00:00Z"; rows=parse_results((F/"recalls.html").read_text(),"https://www.medsafe.govt.nz/hot/Recalls/RecallSearch.asp",at); detail=parse_detail((F/"recall-detail.html").read_text(),rows[0]["source_url"],at)
assert rows[0]["id"]=="37032" and detail["type_of_product"]=="Device" and detail["affected"]=="Product code SMI-1002"
assert parse_results((F/"empty-results.html").read_text(),"https://www.medsafe.govt.nz/hot/Recalls/RecallSearch.asp",at)==[]
assert parse_results((F/"no-match-results.html").read_text(),"https://www.medsafe.govt.nz/hot/Recalls/RecallSearch.asp",at)==[]
try:
    parse_results((F/"malformed-results.html").read_text(),"https://www.medsafe.govt.nz/hot/Recalls/RecallSearch.asp",at)
except ValueError as exc:
    assert "malformed recall row" in str(exc)
else:
    raise AssertionError("malformed Medsafe result row was accepted as an empty success")
try:
    parse_detail("<table><tr><th>Medsafe Reference</th><td> </td></tr></table>", rows[0]["source_url"], at)
except ValueError as exc:
    assert "missing reference" in str(exc)
else:
    raise AssertionError("empty medsafe_reference was accepted")
spec = importlib.util.spec_from_file_location("medsafe_cli", S / "scripts" / "cli.py")
cli = importlib.util.module_from_spec(spec); assert spec.loader; spec.loader.exec_module(cli)
assert cli.matches_term(detail, "SMI-1002")
assert not cli.matches_term(detail, "medsafe_reference"), "key names must not match search term"
assert not cli.matches_term(detail, "RecallDetail.asp"), "source_url must not match search term"
blank = subprocess.run([sys.executable, str(S / "scripts" / "cli.py"), "search", "   ", "--json"], capture_output=True, text=True, timeout=20)
assert blank.returncode == 2 and ("invalid_input" in blank.stderr or "empty value" in blank.stderr), (blank.returncode, blank.stderr)
import test_contract as _tc
_tc.run_parser_tests()
print("[PASS] fixture Medsafe recall list, empty-match HTML, detail validation, nested-table isolation, and value-only search matching"); print("[PASS] contract parsed labelled source fields")
r=subprocess.run([sys.executable,str(S/"scripts"/"cli.py"),"latest","--limit","2","--json"],capture_output=True,text=True,timeout=60)
if r.returncode==0: assert json.loads(r.stdout)["data"]; print("[PASS] live Medsafe recall results")
elif r.returncode in {4,5}: print(f"[SKIP] network Medsafe unavailable: {r.stderr.strip()}")
else: print(r.stderr,file=sys.stderr); raise SystemExit(1)
r=subprocess.run([sys.executable,str(S/"scripts"/"cli.py"),"medicine","olanzapine","--json"],capture_output=True,text=True,timeout=70)
if r.returncode==0:
    payload=json.loads(r.stdout); assert "Zypine" in payload["query"]["coverage"]["ingredient_lookup"]["brands_checked"]
    assert any(row["id"]=="33362" for row in payload["data"]); print("[PASS] live Medsafe ingredient-to-brand recall lookup")
elif r.returncode in {4,5}: print(f"[SKIP] network Medsafe unavailable: {r.stderr.strip()}")
else: print(r.stderr,file=sys.stderr); raise SystemExit(1)
