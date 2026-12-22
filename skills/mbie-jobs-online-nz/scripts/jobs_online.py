"""Parse MBIE Jobs Online consolidated quarterly CSV."""
import csv,io,math,re
from urllib.parse import urljoin
from datetime import datetime
INDUSTRIES={
 "business services","construction","education","health care","hospitality","it","manufacturing","other","primary","sales",
 "agriculture, forestry and fishing","mining","retail trade","accommodation and food services","education and training","health care and social assistance","public administration and safety","transport, postal and warehousing","professional, scientific and technical services","financial and insurance services","administrative and support services","arts and recreation services","other services","wholesale trade","information media and telecommunications","electricity, gas, water and waste services","rental, hiring and real estate services",
}
OCCUPATIONS={"managers","professionals","technicians and trades workers","community and personal service workers","clerical and administrative workers","sales workers","machinery operators and drivers","labourers"}
SKILL_LEVELS={"highly-skilled","skilled","semi-skilled","low-skilled","unskilled"}
REGIONS={"auckland","bay of plenty","canterbury","gisborne/hawkes bay","manawatu-whanganui/taranaki","northland","otago/southland","tasman/nelson/marlborough/west coast","waikato","wellington"}
AGGREGATES={"totalsindex","skilledindex","unskilledindex"}
MONTHS={"march":3,"june":6,"september":9,"december":12}
FILES="https://www.mbie.govt.nz/assets/Data-Files/Business-employment/Employment-skills/Labour-market-reports/Jobs-online-quarterly/"
FILE_NAME=re.compile(r"""["']([^"']*/jobs-online-all-unadjusted-quarterly-data-consolidated-(march|june|september|december)-(20\d\d)\.csv)["'?]""",re.I)
MAX_QUARTERS_BACK=8
def quarters_behind(quarter,today):
 """Whole quarters between a YYYY-MM data quarter and the quarter that last ended."""
 year,month=map(int,quarter.split("-"));return last_ended_quarter(today)-(year*12+month)//3
def last_ended_quarter(today):
 """Quarters since year 0. A quarter has ended only once its last month is over."""
 return (today.year*12+today.month-1)//3
def discover_latest_csv(client,index_url,allowed,today):
 """(body, url, YYYY-MM, how). Index page first; if it cannot be read, try file names newest first.

 Only a plain 404 moves to an older quarter: a blocked or failed request must never look like
 "not published yet" and hand back old data.
 """
 links=[]
 try:
  page=client.fetch_text(index_url,timeout=20,allowed_hosts=allowed)
  links=[(f"{m[3]}-{MONTHS[m[2].lower()]:02d}",urljoin(index_url,m[1])) for m in FILE_NAME.finditer(page)]
 except client.FetchError:pass
 if links:
  quarter,url=max(links);body,_,_=client.fetch_bytes(url,timeout=45,allowed_hosts=allowed);return body,url,quarter,"index page"
 names=list(MONTHS);last=last_ended_quarter(today)
 for number in range(last,last-MAX_QUARTERS_BACK,-1):
  year,quarter_index=divmod(number*3-1,12);month=quarter_index+1
  url=f"{FILES}jobs-online-all-unadjusted-quarterly-data-consolidated-{names[month//3-1]}-{year}.csv"
  try:body,_,_=client.fetch_bytes(url,timeout=45,allowed_hosts=allowed)
  except client.FetchError as exc:
   if str(exc).startswith("HTTP 404 "):continue
   raise
  return body,url,f"{year}-{month:02d}","quarterly file name"
 raise ValueError(f"no Jobs Online consolidated file found for the last {MAX_QUARTERS_BACK} quarters; MBIE may have renamed it")
def classify_series(value):
 normal=value.strip().casefold()
 if normal in INDUSTRIES:return "industry"
 if normal in OCCUPATIONS:return "occupation"
 if normal in SKILL_LEVELS:return "skill_level"
 if normal in REGIONS:return "region"
 if normal in AGGREGATES:return "aggregate"
 return "unknown"
def parse_jobs_csv(text,source_url,retrieved_at,unread=None):
 """Readable rows. MBIE's file has held short and NaN rows; their line numbers go in ``unread`` so the gap can be reported."""
 unread=[] if unread is None else unread
 reader=csv.DictReader(io.StringIO(text.lstrip("\ufeff")));required={"ACTUAL_DATE","KEYA","KEYBB","AVI_SUM"}
 if not reader.fieldnames or not required.issubset(reader.fieldnames):raise ValueError("Jobs Online CSV schema changed")
 rows=[]
 for raw in reader:
  try:
   raw_date=(raw.get("ACTUAL_DATE") or "").strip()
   geography=(raw.get("KEYA") or "").strip()
   series=(raw.get("KEYBB") or "").strip()
   period=datetime.strptime(raw_date,"%d/%m/%Y").date().isoformat()
   value=float((raw.get("AVI_SUM") or "").strip())
  except (TypeError,ValueError):value=math.nan
  if not geography or not series or not math.isfinite(value):
   if any(isinstance(cell,str) and cell.strip() for cell in raw.values()):unread.append(reader.line_num)
   continue
  rows.append({"period":period,"geography":geography,"series":series,"dimension":classify_series(series),"avi":value,"unit":"index","seasonal_adjustment":"unadjusted","source_url":source_url,"retrieved_at":retrieved_at})
 if not rows:raise ValueError("Jobs Online CSV contained no valid rows")
 return rows
