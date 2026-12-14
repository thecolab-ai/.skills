"""Parse MBIE Jobs Online consolidated quarterly CSV."""
import csv,io,math
from datetime import datetime
INDUSTRIES={
 "business services","construction","education","health care","hospitality","it","manufacturing","other","primary","sales",
 "agriculture, forestry and fishing","mining","retail trade","accommodation and food services","education and training","health care and social assistance","public administration and safety","transport, postal and warehousing","professional, scientific and technical services","financial and insurance services","administrative and support services","arts and recreation services","other services","wholesale trade","information media and telecommunications","electricity, gas, water and waste services","rental, hiring and real estate services",
}
OCCUPATIONS={"managers","professionals","technicians and trades workers","community and personal service workers","clerical and administrative workers","sales workers","machinery operators and drivers","labourers"}
SKILL_LEVELS={"highly-skilled","skilled","semi-skilled","low-skilled","unskilled"}
REGIONS={"auckland","bay of plenty","canterbury","gisborne/hawkes bay","manawatu-whanganui/taranaki","northland","otago/southland","tasman/nelson/marlborough/west coast","waikato","wellington"}
AGGREGATES={"totalsindex","skilledindex","unskilledindex"}
def classify_series(value):
 normal=value.strip().casefold()
 if normal in INDUSTRIES:return "industry"
 if normal in OCCUPATIONS:return "occupation"
 if normal in SKILL_LEVELS:return "skill_level"
 if normal in REGIONS:return "region"
 if normal in AGGREGATES:return "aggregate"
 return "unknown"
def parse_jobs_csv(text,source_url,retrieved_at):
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
  except (TypeError,ValueError):continue
  if not geography or not series or not math.isfinite(value):continue
  rows.append({"period":period,"geography":geography,"series":series,"dimension":classify_series(series),"avi":value,"unit":"index","seasonal_adjustment":"unadjusted","source_url":source_url,"retrieved_at":retrieved_at})
 if not rows:raise ValueError("Jobs Online CSV contained no valid rows")
 return rows
