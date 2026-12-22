"""Parsers for Medsafe's public recalls database HTML tables."""
from __future__ import annotations
import html
import re
import unicodedata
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


PRODUCT_COLUMNS = ["product", "active ingredients", "sponsor", "status", "approval date", "notification date"]
_PREVIOUS_NAMES = re.compile(r"\(Previously known as:\s*(.*)\)\s*$", re.I)
_STRENGTH_WORDS = {"mg", "mcg", "g", "ml", "iu", "units"}


def parse_products(text):
    """Read Medsafe's product search grid, checking it holds as many rows as the page states."""
    stated = re.search(r"<strong[^>]*>\s*([\d,]+) records? found\s*</strong>", text, re.I)
    p = Tables(); p.feed(text)
    table = next((t for t in p.tables if t and [cell["text"].casefold() for cell in t[0]] == PRODUCT_COLUMNS), None)
    if not stated or table is None:
        raise ValueError("Medsafe product search did not contain the expected results table")
    products = []
    for row in table[1:]:
        if not any(cell["text"] for cell in row): continue
        if len(row) != len(PRODUCT_COLUMNS) or not row[0]["text"]:
            raise ValueError("Medsafe product search contained a malformed row")
        name = html.unescape(row[0]["text"])  # Some old names are escaped twice at source.
        previous = _PREVIOUS_NAMES.search(name)
        # A comma followed by a space ends the trade name; "1:200,000" does not.
        names = [_PREVIOUS_NAMES.sub("", name).split(", ")[0].strip()]
        if previous: names += [part.strip() for part in previous.group(1).split(", ") if part.strip()]
        products.append({"names": names, "active_ingredients": row[1]["text"]})
    if len(products) != int(stated.group(1).replace(",", "")):
        raise ValueError(f"Medsafe product search stated {stated.group(1)} records but listed {len(products)}")
    return products


def name_words(name):
    """Split a name into comparable words: accents, case, trade marks and punctuation do not matter."""
    plain = unicodedata.normalize("NFKD", re.sub(r"[®™©]", " ", name).replace("&", " and ")).casefold()
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+", plain)


def _without_strength(words):
    """'Zantac 150' is also the brand 'Zantac'."""
    end = len(words)
    while end > 1 and (words[end-1][0].isdigit() or words[end-1] in _STRENGTH_WORDS): end -= 1
    return words[:end] if max((len(word) for word in words[:end] if word.isalpha()), default=0) >= 4 else words


def match_brand(recall_name, brand):
    """Match a whole brand name, never part of one. Returns how it matched, or None."""
    recall, full = name_words(recall_name), name_words(brand)
    for words in (full, _without_strength(full)):
        if not words: continue
        if recall == words: return "same_name" if words == full else "same_name_without_strength"
        if sum(map(len, words)) >= 4 and any(recall[i:i+len(words)] == words for i in range(len(recall)-len(words)+1)):
            return "brand_within_notice_name"
    return None


def select_ingredient_products(products, term):
    """Drop products where the term is only the tail of another ingredient (adrenaline in noradrenaline)."""
    needle = re.escape(term.casefold())
    starts = [bool(re.search(r"(?<![^\W_])" + needle, item["active_ingredients"].casefold())) for item in products]
    if not any(starts): return products, []
    kept, dropped = [], set()
    for item, starts_word in zip(products, starts):
        if starts_word or not re.search(needle, item["active_ingredients"].casefold()): kept.append(item)
        else: dropped.add(item["active_ingredients"])
    return kept, sorted(dropped)
