#!/usr/bin/env python3
"""Query official MBIE Jobs Online advertised-vacancy indices."""
import argparse,json,sys
from datetime import date
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/"lib"))
import nzfetch  # noqa: E402
from jobs_online import discover_latest_csv,parse_jobs_csv,quarters_behind  # noqa: E402
from result_contract import result_envelope,utc_now  # noqa: E402
INDEX="https://www.mbie.govt.nz/business-and-employment/employment-and-skills/labour-market-reports-data-and-analysis/jobs-online";ALLOWED={"mbie.govt.nz","www.mbie.govt.nz"};WARN=["Advertised-vacancy indices are not employment, hiring or unique job-opening counts.","Quarterly series are unadjusted; prefer annual comparisons.","Do not combine with listing counts unless definitions and deduplication are explicit."]
def parser():
 r=argparse.ArgumentParser(description=__doc__);c=r.add_subparsers(dest="command",required=True)
 x=c.add_parser("latest");x.add_argument("--limit",type=int,default=50);x.add_argument("--json",action="store_true")
 for name,pos in (("occupation","query"),("industry","name"),("region","name")):
  x=c.add_parser(name);x.add_argument(pos);x.add_argument("--limit",type=int,default=50);x.add_argument("--json",action="store_true")
 x=c.add_parser("skill-level");x.add_argument("number",type=int);x.add_argument("--limit",type=int,default=50);x.add_argument("--json",action="store_true")
 x=c.add_parser("trend");x.add_argument("--from",dest="from_date",required=True);x.add_argument("--to",dest="to_date",required=True);x.add_argument("--limit",type=int,default=50);x.add_argument("--json",action="store_true")
 x=c.add_parser("definitions");x.add_argument("--limit",type=int,default=50);x.add_argument("--json",action="store_true")
 return r
def parse_input_date(value,option):
 try:parsed=date.fromisoformat(value)
 except ValueError as exc:raise LookupError(f"{option} must be a valid YYYY-MM-DD date") from exc
 if parsed.isoformat()!=value:raise LookupError(f"{option} must be a valid YYYY-MM-DD date")
 return parsed
def select(rows,column,term,what):
 """Rows whose label contains the term; an unknown label is an error, not an empty success."""
 found=[r for r in rows if term.casefold()==r[column].casefold()] or [r for r in rows if term.casefold() in r[column].casefold()]
 if not found:raise LookupError(f"no {what} matches {term!r}; published values: {', '.join(sorted({r[column] for r in rows}))}")
 return found
def main():
 a=parser().parse_args();stamp=utc_now();warnings=list(WARN);source=INDEX;meta={"publisher":"Ministry of Business, Innovation and Employment","retrieved_at":stamp};freshness="quarterly"
 try:
  if not 1<=a.limit<=100:raise LookupError("--limit must be between 1 and 100")
  start=end=None
  if a.command=="trend":
   start=parse_input_date(a.from_date,"--from");end=parse_input_date(a.to_date,"--to")
   if start>end:raise LookupError("--from must not be after --to")
  if a.command=="skill-level" and a.number not in {1,2,3,4,5}:raise LookupError("skill level must be 1 to 5")
  if a.command in {"occupation","industry","region"}:
   term=(a.query if a.command=="occupation" else a.name).strip()
   if not term:raise LookupError(f"{a.command} filter must not be empty")
  if a.command=="definitions":
   data={"AVI":"All Vacancies Index based on raw unweighted advertisements from four job boards","unit":"index, not a vacancy count","seasonal_adjustment":"quarterly series are unadjusted","deduplication":"duplicates within and across job boards and months are removed","source_url":INDEX,"retrieved_at":stamp}
  else:
   body,source,quarter,how=discover_latest_csv(nzfetch,INDEX,ALLOWED,date.fromisoformat(stamp[:10]))
   unread=[];rows=parse_jobs_csv(body.decode("utf-8-sig"),source,stamp,unread);newest=max(r["period"] for r in rows)
   if newest[:7]!=quarter:raise ValueError(f"file named for {quarter} holds data to {newest}; refusing to label it")
   freshness=f"data to the {quarter} quarter";meta.update(latest_data=newest,data_quarter=quarter,first_period=min(r["period"] for r in rows),file_found_by=how)
   behind=quarters_behind(quarter,date.fromisoformat(stamp[:10]))
   if behind>2:warnings.append(f"STALE: the newest file found is {quarter}, {behind} quarters old. A newer release may exist under another name; check {INDEX}")
   if how!="index page":warnings.append("MBIE's index page could not be read, so the newest file was found by its published quarterly file name. A renamed newer file would be missed.")
   if a.command=="latest":
    rows=[r for r in rows if r["period"]==newest]
   elif a.command in {"occupation","industry"}:rows=select([r for r in rows if r["dimension"]==a.command],"series",term,a.command)
   elif a.command=="region":rows=select(rows,"geography",term,"region")
   elif a.command=="skill-level":
    labels={1:"Highly-Skilled",2:"Skilled",3:"Semi-Skilled",4:"Low-Skilled",5:"Unskilled"}
    rows=[r for r in rows if r["dimension"]=="skill_level" and r["series"]==labels[a.number]]
   else:
    first=meta["first_period"];rows=[r for r in rows if start<=date.fromisoformat(r["period"])<=end]
    if not rows:raise LookupError(f"no published quarter between {start} and {end}; data runs {first} to {newest}")
    if str(end)>newest:warnings.append(f"The range runs past the newest published quarter ({newest}).")
    if str(start)<first:warnings.append(f"The range starts before the first published quarter ({first}).")
   # The file runs oldest first; without this a bounded lookup returns only 2010 figures.
   if a.command in {"occupation","industry","region","skill-level"}:rows=sorted(rows,key=lambda r:r["period"],reverse=True)
   data=rows[:a.limit];meta.update(matched=len(rows),returned=len(data),complete=len(data)==len(rows) and not unread)
   if unread:warnings.append(f"INCOMPLETE: {len(unread)} row(s) of MBIE's file could not be read, so a quarter or series may be missing here. First at line {unread[0]}.")
   if len(data)<len(rows):warnings.append(f"Partial: showing {len(data)} of {len(rows)} matching rows. Raise --limit (maximum 100) or narrow the query.")
  env=result_envelope(ok=True,source_name="MBIE Jobs Online",source_url=source,retrieved_at=stamp,freshness=freshness,query=vars(a),data=data,warnings=warnings,blocked=False);env["meta"]={"source_url":source,**meta}
  if a.json:print(json.dumps(env,indent=2,ensure_ascii=False))
  else:
   print(json.dumps(data,indent=2,ensure_ascii=False))
   for line in (f"{freshness}; source {source}; retrieved {stamp}",*warnings):print(line,file=sys.stderr)
  return 0
 except LookupError as e:print(json.dumps({"error":"invalid_input","message":str(e)}),file=sys.stderr);return 2
 except ValueError as e:print(json.dumps({"error":"source_schema_failure","message":str(e)}),file=sys.stderr);return 6
 except nzfetch.RateLimited as e:print(json.dumps({"error":"rate_limited","message":str(e),"retry_after":e.retry_after}),file=sys.stderr);return 4
 except nzfetch.Blocked as e:print(json.dumps({"error":"blocked","message":str(e)}),file=sys.stderr);return 4
 except nzfetch.FetchError as e:print(json.dumps({"error":"source_unavailable","message":str(e)}),file=sys.stderr);return 5
if __name__=="__main__":raise SystemExit(main())
