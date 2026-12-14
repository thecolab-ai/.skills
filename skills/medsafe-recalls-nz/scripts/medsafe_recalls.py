"""Parsers for Medsafe's public recalls database HTML tables."""
from __future__ import annotations
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, parse_qs

class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[]; self.tables=[]; self._stack=[]
    def _close_cell(self, frame):
        if frame["cell"] is not None:
            frame["row"].append({"text":" ".join("".join(frame["cell"]).replace("\xa0"," ").split()),"href":frame["href"]})
            frame["cell"]=None; frame["href"]=None
    def _close_row(self, frame):
        self._close_cell(frame)
        if frame["row"] is not None:
            self.rows.append(frame["row"])
            frame["rows"].append(frame["row"])
            frame["row"]=None
    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._stack.append({"rows": [], "row": None, "cell": None, "href": None})
        elif not self._stack:
            return
        elif tag == "tr":
            frame=self._stack[-1]
            self._close_row(frame)
            frame["row"]=[]
        elif tag in {"td","th"}:
            frame=self._stack[-1]
            if frame["row"] is not None:
                self._close_cell(frame)
                frame["cell"]=[]; frame["href"]=None
        elif tag == "a":
            frame=self._stack[-1]
            if frame["cell"] is not None:
                href=dict(attrs).get("href")
                if href is not None: frame["href"]=href
        elif tag == "br":
            frame=self._stack[-1]
            if frame["cell"] is not None: frame["cell"].append(" ")
    def handle_data(self, data):
        if self._stack and self._stack[-1]["cell"] is not None:
            self._stack[-1]["cell"].append(data)
    def handle_endtag(self, tag):
        if not self._stack:
            return
        frame=self._stack[-1]
        if tag in {"td","th"}:
            self._close_cell(frame)
        elif tag == "tr":
            self._close_row(frame)
        elif tag == "table":
            self._close_row(frame)
            self._stack.pop()
            self.tables.append(frame["rows"])

def parse_results(text, base, retrieved):
    p=Tables(); p.feed(text); out=[]
    expected = ["date", "brand name", "recall action"]
    result_tables=[]
    for table in p.tables:
        header_index=next((index for index,row in enumerate(table) if [cell["text"].casefold() for cell in row] == expected),None)
        if header_index is not None: result_tables.append((table,header_index))
    if not result_tables:
        if re.search(
            r'no (?:matching )?(?:recalls|results)|nothing was found matching your search criteria',
            text,
            re.I,
        ):
            return []
        raise ValueError("Medsafe results page did not contain the expected results table")
    for table,header_index in result_tables:
        for row in table[header_index+1:]:
            if not row or not any(cell["text"] for cell in row): continue
            if len(row)!=3 or not row[1]["href"] or "RecallDetail.asp" not in row[1]["href"]:
                raise ValueError("Medsafe results table contained a malformed recall row")
            url=urljoin(base,row[1]["href"]); rid=parse_qs(urlparse(url).query).get("ID",[None])[0]
            # Medsafe legitimately publishes some rows with a blank Recall
            # Action cell, but date, brand and a detail ID identify a record.
            if not rid or not row[0]["text"] or not row[1]["text"]:
                raise ValueError("Medsafe results table contained a malformed recall row")
            out.append({"id":rid,"date_commenced":row[0]["text"],"brand":row[1]["text"],"recall_action":row[2]["text"],"source_url":url,"retrieved_at":retrieved})
    return out

def parse_detail(text, source, retrieved):
    p=Tables(); p.feed(text); fields={}
    for table in p.tables:
        candidate={}
        for row in table:
            if len(row)==2:
                key=re.sub(r"[^a-z0-9]+","_",row[0]["text"].lower()).strip("_")
                if key: candidate[key]=row[1]["text"] or None
        if candidate.get("medsafe_reference"):
            fields=candidate
            break
    if not fields.get("medsafe_reference"): raise ValueError("Medsafe detail table missing reference")
    fields.update({"id":fields["medsafe_reference"],"source_url":source,"retrieved_at":retrieved})
    return fields
