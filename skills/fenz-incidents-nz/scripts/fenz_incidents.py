"""Parsers for labelled FENZ operational reports and annual incident downloads."""
import csv
import io
import re
import zipfile
from html.parser import HTMLParser
from html import unescape
from urllib.parse import urljoin, urlparse
PUBLISHER = "Fire and Emergency New Zealand"
LICENCE = "CC BY-NC-ND 4.0"
LABELS = {
    "Incident number": "incident_number", "Date and time": "date_and_time",
    "Location": "location", "Duration": "duration",
    "Attending Stations/Brigades": "attending_stations_brigades", "Stations": "stations",
    "Call Type": "call_type", "Call type": "call_type",
}
SKIP_TAGS = {"script", "style", "noscript", "footer", "nav", "aside"}
BOUNDARY_SKIP_TAGS = {"footer", "nav", "aside"}
SKIP_ROLES = {"contentinfo", "navigation", "complementary"}
FLUSH_TAGS = {"dt", "dd", "th", "td", "div", "p", "li", "h1", "h2", "h3", "br"}
CELL_TAGS = {"dt", "dd", "th", "td"}
EMPTY_VALUE_TAGS = {"dd", "td"}
BOUNDARY_END_TAGS = {"tr", "table", "dl", "main", "article", "section"}
TRACKED_TAGS = CELL_TAGS | BOUNDARY_END_TAGS | {"div", "p"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


def _is_footer_attr(attrs):
    for name, value in attrs:
        if not value:
            continue
        low_name = name.lower()
        low_val = value.lower()
        if low_name == "role" and low_val.strip() in SKIP_ROLES:
            return True
        if low_name in {"id", "class"}:
            for token in low_val.split():
                if token in {"footer", "site-footer", "page-footer"}:
                    return True
    return False


class IncidentText(HTMLParser):
    """Preserve visible labelled cells across dl and table page layouts."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.buffer = []
        self.skip = 0
        self._stack = []

    def flush(self):
        value = " ".join("".join(self.buffer).split())
        if value:
            self.parts.append(value)
        self.buffer = []

    def mark_boundary(self):
        if self.parts and self.parts[-1] is not None:
            self.parts.append(None)

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        footer_like = tag in BOUNDARY_SKIP_TAGS or _is_footer_attr(attrs)
        is_skip = tag in SKIP_TAGS or footer_like
        if footer_like:
            self.flush()
            self.mark_boundary()
        elif tag in FLUSH_TAGS:
            self.flush()
        if is_skip:
            self.skip += 1
            if tag not in VOID_TAGS:
                self._stack.append((tag, len(self.parts), True))
        elif tag in TRACKED_TAGS:
            self._stack.append((tag, len(self.parts), False))

    def handle_data(self, data):
        if not self.skip:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if (tag in FLUSH_TAGS or tag in BOUNDARY_END_TAGS) and not self.skip:
            self.flush()
        match = None
        for idx in range(len(self._stack) - 1, -1, -1):
            if self._stack[idx][0] == tag:
                match = idx
                break
        if match is None:
            return
        popped = self._stack[match:]
        del self._stack[match:]
        for ptag, start_len, started_skip in reversed(popped):
            if started_skip:
                self.skip = max(0, self.skip - 1)
            elif not self.skip:
                emitted_count = sum(1 for item in self.parts[start_len:] if item is not None)
                if ptag in EMPTY_VALUE_TAGS and emitted_count == 0:
                    self.mark_boundary()
                elif ptag in {"p", "div"} and emitted_count == 0 and not any(t in CELL_TAGS for t, _, _ in self._stack):
                    self.mark_boundary()
                elif ptag in BOUNDARY_END_TAGS:
                    self.mark_boundary()
                elif ptag == "div" and emitted_count > 1:
                    self.mark_boundary()


def parse_incident_lines(lines, source, at):
    tokens = []
    for line in lines:
        if line is None:
            if tokens and tokens[-1] is not None:
                tokens.append(None)
            continue
        cleaned = " ".join(line.split())
        if cleaned:
            tokens.append(cleaned)
    out, row = [], {}
    for index, label in enumerate(tokens):
        if label is None:
            continue
        key = LABELS.get(label)
        if key is None:
            continue
        if key == "incident_number":
            if row:
                out.append(row)
            row = {}
        value = tokens[index + 1] if index + 1 < len(tokens) else ""
        if value is None or value in LABELS:
            value = ""
        if key == "incident_number" or row:
            row[key] = value
    if row:
        out.append(row)
    if not out:
        raise ValueError("FENZ page contained no labelled incident records")
    for row in out:
        if not all(row.get(key) for key in ("incident_number", "date_and_time")):
            raise ValueError("FENZ incident record is missing required fields")
        for key in ("location", "call_type"):
            row.setdefault(key, "")
        row["incomplete_fields"] = [key for key, value in row.items() if not value]
        row.update({"classification_status": "preliminary operational report", "source_url": source,
                    "publisher": PUBLISHER, "licence": LICENCE, "retrieved_at": at})
        date = re.match(r"(\d{2})/(\d{2})/(\d{4})", row["date_and_time"])
        if date:
            row["latest_data"] = f"{date[3]}-{date[2]}-{date[1]}"
    return out


def parse_incidents(text, source, at):
    parser = IncidentText()
    parser.feed(text)
    parser.flush()
    return parse_incident_lines(parser.parts, source, at)


def parse_annual_resources(document, source_url, retrieved_at):
 host=urlparse(source_url).hostname;rows=[]
 for href,body in re.findall(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',document,re.I|re.S):
  title=" ".join(re.sub(r"<[^>]+>"," ",unescape(body)).split());match=re.search(r"Incident Data\s+(20\d{2})[-/]([0-9]{2})",title,re.I)
  if not match:continue
  url=urljoin(source_url,unescape(href))
  if urlparse(url).hostname!=host:continue
  rows.append({"financial_year":f"{match.group(1)}-{match.group(2)}","title":title,"download_url":url,"source_url":source_url,"publisher":PUBLISHER,"licence":LICENCE,"retrieved_at":retrieved_at})
 rows=list({row["financial_year"]:row for row in rows}.values())
 if not rows:raise ValueError("FENZ annual data page contained no incident dataset links")
 return sorted(rows,key=lambda row:row["financial_year"])


def _tabular_bytes(body, dataset_url):
 source_name=urlparse(dataset_url or "").path.lower()
 if body[:4]==b"PK\x03\x04":
  try:
   with zipfile.ZipFile(io.BytesIO(body)) as archive:
    names=[name for name in archive.namelist() if name.lower().endswith((".txt",".tsv",".tab",".csv")) and not name.endswith("/") and not name.startswith("__MACOSX/")]
    if not names:raise ValueError("FENZ incident archive contained no tabular file")
    member=sorted(names)[0]
    return archive.read(member),member.lower()
  except (zipfile.BadZipFile,OSError) as exc:raise ValueError(f"FENZ incident archive could not be opened: {exc}") from exc
 return body,source_name


def aggregate_annual(body, dataset_url, retrieved_at, financial_year, *, region=None, incident_type=None, metadata_url=None):
 raw,source_name=_tabular_bytes(body,dataset_url)
 try:
  text=raw.decode("utf-16") if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else raw.decode("utf-8-sig")
 except UnicodeDecodeError:text=raw.decode("cp1252")
 delimiter="," if source_name.endswith(".csv") else "\t"
 reader=csv.DictReader(io.StringIO(text,newline=""),delimiter=delimiter)
 if not reader.fieldnames:raise ValueError("FENZ incident table has no header")
 columns={re.sub(r"[^a-z0-9]","",name.casefold()):name for name in reader.fieldnames if name}
 def find(*names):return next((columns[name] for name in names if name in columns),None)
 incident_col=find("incidentid");region_col=find("regionalcouncil","regionalcouncilname","region");type_col=find("incidentname","incidenttypename","incidenttype","incidentgroupname","groupname","incidentdescription")
 if not incident_col or not region_col or not type_col:raise ValueError("FENZ incident table is missing Incident ID, Regional Council or Incident Type")
 groups={}
 for row in reader:
  area=" ".join((row.get(region_col) or "Unknown").split());kind=" ".join((row.get(type_col) or "Unknown").split());incident=" ".join((row.get(incident_col) or "").split())
  if region and region.casefold() not in area.casefold():continue
  if incident_type and incident_type.casefold() not in kind.casefold():continue
  group=groups.setdefault((area,kind),{"exposures":0,"incidents":set()});group["exposures"]+=1
  if incident:group["incidents"].add(incident)
 output=[]
 provenance="FENZ annual CSV incident table" if delimiter=="," else "FENZ annual tab-delimited incident table"
 for (area,kind),counts in groups.items():
  output.append({"financial_year":financial_year,"regional_council":area,"incident_type":kind,"exposures":counts["exposures"],"incidents":len(counts["incidents"]),"unit_note":"source has one row per exposure; incidents are distinct Incident ID values","dataset_url":dataset_url,"metadata_url":metadata_url,"source_url":dataset_url,"publisher":PUBLISHER,"licence":LICENCE,"latest_data":financial_year,"retrieved_at":retrieved_at,"provenance":provenance})
 return sorted(output,key=lambda row:(-row["incidents"],row["regional_council"],row["incident_type"]))
