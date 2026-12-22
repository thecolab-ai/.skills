#!/usr/bin/env python3
import json,subprocess,sys
from pathlib import Path
S=Path(__file__).resolve().parents[1];sys.path.insert(0,str(S.parents[1]/"lib"))
from police_data_catalog import parse_catalog,parse_tableau  # noqa: E402
source="https://www.police.govt.nz/about-us/publications-statistics/data-and-statistics/policedatanz";stamp="2026-07-19T00:00:00Z"
rows=parse_catalog((S/"tests/fixtures/catalog.html").read_text(),source,stamp);assert len(rows)==2 and {r["measure"] for r in rows}=={"victimisations","proceedings"}
t=parse_tableau((S/"tests/fixtures/report.html").read_text(),rows[0]["report_url"],stamp);assert t["workbook"]=="Victimisations" and t["view"]=="Summary" and t["row_retrieval_supported"] is False
print("[PASS] fixture Police report catalogue and official Tableau workbook reference")
unsupported=subprocess.run([sys.executable,str(S/"scripts/cli.py"),"demographics","--measure","age","--json"],capture_output=True,text=True);assert unsupported.returncode==7 and "cannot be answered honestly" in unsupported.stderr
print("[PASS] unsupported statistical filters cannot return unrelated catalogue success")
try:
 run=subprocess.run([sys.executable,str(S/"scripts/cli.py"),"datasets","--limit","2","--json"],capture_output=True,text=True,timeout=45)
except subprocess.TimeoutExpired:
 print("[SKIP] Police datasets live probe timed out")
else:
 if run.returncode==0:
  p=json.loads(run.stdout);assert isinstance(p["data"],list) and len(p["data"])>=1 and p["data"][0].get("report_url");print("[PASS] live official Police datasets catalogue")
 elif run.returncode in {4,5}:print(f"[SKIP] Police source blocked/unavailable: {run.stderr.strip()}")
 else:print(run.stderr,file=sys.stderr);raise SystemExit(1)
try:
 run=subprocess.run([sys.executable,str(S/"scripts/cli.py"),"area","Northland","--json"],capture_output=True,text=True,timeout=90)
except subprocess.TimeoutExpired:
 print("[SKIP] Police statistics live probe timed out")
else:
 if run.returncode==0:
  rows=json.loads(run.stdout)["data"]["rows"];assert rows[-1]["count"]>0 and int(rows[-1]["period"])>=2026;print("[PASS] live Police district statistics")
 elif run.returncode in {4,5}:print(f"[SKIP] Police statistics gated on this network: {run.stderr.strip()}")
 else:print(run.stderr,file=sys.stderr);raise SystemExit(1)
