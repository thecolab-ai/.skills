#!/usr/bin/env python3
import json,subprocess,sys
from pathlib import Path
S=Path(__file__).resolve().parents[1];sys.path.insert(0,str(S/"scripts"))
from jobs_online import parse_jobs_csv  # noqa: E402
rows=parse_jobs_csv((S/"tests/fixtures/jobs.csv").read_text(),"https://www.mbie.govt.nz/assets/jobs.csv","2026-07-19T00:00:00Z")
assert len(rows)==3 and rows[0]["period"]=="2026-03-01" and rows[0]["avi"]==112.5 and rows[0]["seasonal_adjustment"]=="unadjusted"
assert [row["dimension"] for row in rows]==["industry","occupation","skill_level"]
# Regression: live MBIE Jobs Online industry groups, regions, aggregates, short rows, and NaN values.
live_shape_csv = (
    "ACTUAL_DATE,KEYA,KEYBB,AVI_SUM\n"
    " 01/03/2026 ,Auckland,Health care,115.2\n"
    "01/03/2026,Auckland,Business services,100.18\n"
    "01/03/2026,Auckland,IT,92.4\n"
    "01/03/2026,New Zealand,Auckland,108.0\n"
    "01/03/2026,New Zealand,TotalsIndex,104.5\n"
    "01/03/2026,Auckland,IT,nan\n"
    "01/03/2026,Auckland\n"
)
parsed = parse_jobs_csv(live_shape_csv, "https://www.mbie.govt.nz/assets/jobs.csv", "2026-07-19T00:00:00Z")
assert [(r["series"], r["dimension"]) for r in parsed] == [
    ("Health care", "industry"),
    ("Business services", "industry"),
    ("IT", "industry"),
    ("Auckland", "region"),
    ("TotalsIndex", "aggregate"),
], parsed
print("[PASS] fixture Jobs Online period, geography, series, industry/region/aggregate classification, and malformed-row handling")
for invalid in (
    ("trend","--from","bad","--to","2026-03-01"),
    ("trend","--from","2026-06-01","--to","2026-03-01"),
    ("industry","   "),
    ("occupation",""),
):
 run=subprocess.run([sys.executable,str(S/"scripts/cli.py"),*invalid,"--json"],capture_output=True,text=True,timeout=10)
 assert run.returncode==2, (invalid, run.returncode, run.stderr)
print("[PASS] Jobs Online trend dates and empty queries fail before source retrieval")
run=subprocess.run([sys.executable,str(S/"scripts/cli.py"),"industry","Health care","--limit","2","--json"],capture_output=True,text=True,timeout=90)
if run.returncode==0:
 p=json.loads(run.stdout);assert p["data"] and all(r["dimension"]=="industry" and "health care" in r["series"].casefold() for r in p["data"]);print("[PASS] live official MBIE consolidated Jobs Online CSV (industry Health care)")
elif run.returncode in {4,5}:print(f"[SKIP] MBIE blocked/unavailable: {run.stderr.strip()}")
else:print(run.stderr,file=sys.stderr);raise SystemExit(1)
