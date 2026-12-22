#!/usr/bin/env python3
"""Official NZ Police statistics by district, year and offence, plus reports and definitions."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/"lib"))
import nzfetch  # noqa: E402
from police_data_catalog import parse_catalog,parse_tableau  # noqa: E402
from police_statistics import MEASURES,StatisticsError,statistics  # noqa: E402
from result_contract import result_envelope,utc_now  # noqa: E402
SOURCE="https://www.police.govt.nz/about-us/publications-statistics/data-and-statistics/policedatanz";ALLOWED={"police.govt.nz","www.police.govt.nz","public.tableau.com"};WARN=["Recorded crime is not a direct measure of total underlying crime prevalence.","Preserve suppression, rounding and small-cell rules from the selected report.","Do not use these descriptors for person-level, address-level or predictive-policing outputs.","'Total' rows already include the rows beside them. Never add them together.","Police districts are not council areas. Comparing districts needs their populations."]
def parser():
 r=argparse.ArgumentParser(description=__doc__);c=r.add_subparsers(dest="command",required=True)
 for name in ("victimisations","proceedings","datasets","definitions"):
  x=c.add_parser(name);x.add_argument("--limit",type=int,default=50);x.add_argument("--json",action="store_true")
 x=c.add_parser("trend");x.add_argument("--offence",required=True);x.add_argument("--area",default="New Zealand",help="Police district (default: New Zealand)");x.add_argument("--measure",choices=("victimisations","proceedings"),default="victimisations");x.add_argument("--limit",type=int,default=50);x.add_argument("--json",action="store_true")
 x=c.add_parser("area");x.add_argument("name",help="Police district, e.g. Northland, or 'New Zealand'");x.add_argument("--measure",choices=tuple(MEASURES),default="victimisations");x.add_argument("--breakdown",action="store_true",help="Split by offence (or by type, for demand)");x.add_argument("--year",type=int,help="One year only");x.add_argument("--limit",type=int,default=50);x.add_argument("--json",action="store_true")
 x=c.add_parser("demographics");x.add_argument("--measure",required=True);x.add_argument("--limit",type=int,default=50);x.add_argument("--json",action="store_true")
 return r
def mark_supported(report):
 """Point at the command that returns rows from this report's workbook."""
 table=report["tableau"]
 for measure,spec in MEASURES.items():
  if table["workbook"]==spec["workbook"]:
   table["row_retrieval_supported"]=report["row_retrieval_supported"]=True;table.pop("blocked_reason",None);table["row_command"]=f"area NAME --measure {measure}"
def format_human(command, data):
 lines=[]
 if command in {"area","trend"}:
  lines.append(f"New Zealand Police - {data['measure']} - {data['area']}")
  lines.append(f"Counts {data['counts']}. Workbook published {data['workbook_published']}.")
  for row in data["rows"]:
   note="" if row["coverage"] in {"full year","month"} else f" ({row['coverage']})"
   count="not published" if row["count"] is None else f"{row['count']:,}"
   lines.append(f"  {row['period']} {row['category']}: {count}{note}")
  if data.get("rows_omitted"):lines.append(f"  ... {data['rows_omitted']} earlier row(s) not shown; raise --limit or use --year")
  lines+=[f"Warning: {w}" for w in ([data["stale"]] if data["stale"] else [])+WARN]+[f"Source: {u}" for u in data["source_urls"]]
  return "\n".join(lines)
 if command=="definitions" and isinstance(data,dict):
  lines.append("New Zealand Police — Police Data NZ definitions")
  for key in ("RCVS","RCOS","update_cadence","licence","source_url"):
   if data.get(key):lines.append(f"  {key}: {data[key]}")
  for w in data.get("warnings") or []:lines.append(f"  Warning: {w}")
  return "\n".join(lines)
 if isinstance(data,list):
  lines.append(f"Police Data NZ ({command}): {len(data)} report(s)")
  for row in data:
   lines.append(f"- {row.get('title')} [{row.get('measure')}]")
   lines.append(f"  Report: {row.get('report_url')}")
   tb=row.get("tableau")
   if isinstance(tb,dict) and tb.get("tableau_url"):lines.append(f"  Tableau: {tb['tableau_url']}")
   elif isinstance(tb,dict) and tb.get("status"):lines.append(f"  Tableau: {tb['status']}")
  return "\n".join(lines)
 return json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)
def main():
 a=parser().parse_args();stamp=utc_now()
 try:
  if not 1<=a.limit<=100:raise ValueError("--limit must be between 1 and 100")
  if a.command=="demographics":
   print(json.dumps({"error":"unsupported_operation","code":7,"message":"The Police export has no tested table of victims or offenders by age, sex or ethnicity, so this cannot be answered honestly. Use `datasets` to open the official report."},allow_nan=False),file=sys.stderr);return 7
  if a.command in {"trend","area"}:
   get=lambda url:nzfetch.fetch_text(url,timeout=60,allowed_hosts={"public.tableau.com"})
   data=statistics(a.measure,a.area if a.command=="trend" else a.name,get,offence=getattr(a,"offence",None),breakdown=getattr(a,"breakdown",False),year=getattr(a,"year",None))
   omitted=max(0,len(data["rows"])-a.limit);data["rows"]=data["rows"][-a.limit:];data["rows_omitted"]=omitted
   env=result_envelope(ok=True,source_name="New Zealand Police - Police Data NZ",source_url=data["source_urls"][-1],retrieved_at=stamp,freshness=f"workbook published {data['workbook_published']}",query=vars(a),data=data,warnings=WARN+([data["stale"]] if data["stale"] else [])+([f"PARTIAL: {omitted} earlier row(s) left out by --limit"] if omitted else []),blocked=False)
   print(json.dumps(env,indent=2,ensure_ascii=False,allow_nan=False) if a.json else format_human(a.command,data))
   return 0
  html=nzfetch.fetch_text(SOURCE,timeout=30,allowed_hosts=ALLOWED);reports=parse_catalog(html,SOURCE,stamp)
  if a.command=="victimisations":reports=[r for r in reports if r["measure"]=="victimisations"]
  elif a.command=="proceedings":reports=[r for r in reports if r["measure"]=="proceedings"]
  if a.command=="definitions":
   data={"RCVS":"Recorded Crime Victims Statistics: crimes with an identified victim; introduced 2014-15","RCOS":"Recorded Crime Offenders Statistics: includes crimes without a clear victim; introduced 2014-15","update_cadence":"last working day of each month","licence":"Creative Commons Attribution 4.0 International","source_url":SOURCE,"retrieved_at":stamp,"warnings":WARN}
  else:
   data=[]
   for report in reports[:a.limit]:
    try:report["tableau"]=parse_tableau(nzfetch.fetch_text(report["report_url"],timeout=25,allowed_hosts=ALLOWED),report["report_url"],stamp);mark_supported(report)
    except nzfetch.RateLimited:raise
    except nzfetch.Blocked:raise
    except (nzfetch.FetchError,ValueError):report["tableau"]={"status":"unavailable_or_schema_changed"}
    report["requested_filters"]={k:v for k,v in vars(a).items() if k not in {"json","limit","command"}};data.append(report)
  env=result_envelope(ok=True,source_name="New Zealand Police - Police Data NZ",source_url=SOURCE,retrieved_at=stamp,freshness="updated on the last working day of each month",query=vars(a),data=data,warnings=WARN+([f"PARTIAL: showing {len(data)} of {len(reports)} reports; raise --limit"] if a.command!="definitions" and len(data)<len(reports) else []),blocked=False)
  if a.json:print(json.dumps(env,indent=2,ensure_ascii=False,allow_nan=False))
  else:print(format_human(a.command,data))
  return 0
 except StatisticsError as e:print(json.dumps({"error":{2:"invalid_input",7:"unsupported_operation"}.get(e.code,"schema_failure"),"code":e.code,"message":str(e)},ensure_ascii=False,allow_nan=False),file=sys.stderr);return e.code
 except ValueError as e:print(json.dumps({"error":"invalid_input_or_source_schema","message":str(e)},allow_nan=False),file=sys.stderr);return 2 if str(e).startswith("--") else 6
 except nzfetch.RateLimited as e:print(json.dumps({"error":"rate_limited","message":str(e),"retry_after":e.retry_after},allow_nan=False),file=sys.stderr);return 4
 except nzfetch.Blocked as e:print(json.dumps({"error":"blocked","message":str(e)},allow_nan=False),file=sys.stderr);return 4
 except nzfetch.FetchError as e:print(json.dumps({"error":"source_unavailable","message":str(e)},allow_nan=False),file=sys.stderr);return 5
if __name__=="__main__":raise SystemExit(main())
