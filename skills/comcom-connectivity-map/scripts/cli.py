#!/usr/bin/env python3
"""Inspect ComCom telecommunications connectivity map public metadata."""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import pathlib
import posixpath
import re
import sys
import urllib.parse
import zipfile
import xml.etree.ElementTree as ET
import zlib
from html.parser import HTMLParser
from io import BytesIO
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE = "https://www.comcom.govt.nz"
CONNECTIVITY_URL = (
    BASE
    + "/regulated-industries/telecommunications/monitoring-the-telecommunications-market/"
    + "telecommunications-connectivity-map/"
)
ANNUAL_REPORT_URL = (
    BASE
    + "/regulated-industries/telecommunications/monitoring-the-telecommunications-market/"
    + "annual-monitoring-report/"
)
DEFAULT_TIMEOUT = 10
ALLOWED_HOSTS = ("www.comcom.govt.nz",)
LICENCE = "CC BY 4.0 (Commerce Commission site default: https://www.comcom.govt.nz/using-our-website/copyright/)"
XLSX_NS = {"a": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
OFFICE_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
EXIT_INVALID_INPUT = 2
EXIT_BLOCKED = 4
EXIT_UPSTREAM_UNAVAILABLE = 5
EXIT_SCHEMA_FAILURE = 6


class SkillError(RuntimeError):
    def __init__(self, message: str, *, code: str = "error", source_url: str | None = None):
        super().__init__(message)
        self.code = code
        self.source_url = source_url


def exit_code_for_error(code: str) -> int:
    if code == "invalid_input":
        return EXIT_INVALID_INPUT
    if code == "blocked_by_upstream":
        return EXIT_BLOCKED
    if code == "schema_error":
        return EXIT_SCHEMA_FAILURE
    return EXIT_UPSTREAM_UNAVAILABLE


def clean_text(value: Any) -> str:
    text = html.unescape(str(value or "")).replace("\xa0", " ")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def fetched_at() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def absolute_url(base_url: str, href: str) -> str:
    return urllib.parse.urljoin(base_url, html.unescape(href))


def fetch_bytes(url: str, timeout: int = DEFAULT_TIMEOUT) -> tuple[bytes, str, str]:
    try:
        body, content_type, final_url = nzfetch.fetch_bytes(
            url, timeout=timeout, browser_headers=False, allowed_hosts=ALLOWED_HOSTS
        )
        return body, final_url, content_type
    except nzfetch.Blocked as exc:
        raise SkillError(
            f"network error: {exc} from {url}; public source appears bot-blocked.",
            code="blocked_by_upstream",
            source_url=url,
        ) from exc
    except nzfetch.FetchError as exc:
        text = str(exc)
        if re.match(r"HTTP (404|410)\b", text) and not exc.limited:
            code = "dead_link"
        elif "timed out" in text or "timeout" in text:
            code = "network_timeout"
        else:
            code = "network_error"
        raise SkillError(f"{text} ({url})", code=code, source_url=url) from exc


def fetch_text(url: str, timeout: int = DEFAULT_TIMEOUT) -> tuple[str, str]:
    body, final_url, content_type = fetch_bytes(url, timeout=timeout)
    text = body.decode("utf-8", "replace")
    if looks_like_bot_block(text, content_type):
        raise SkillError(
            f"{url} returned an Incapsula/bot-challenge page instead of public content.",
            code="blocked_by_upstream",
            source_url=url,
        )
    return text, final_url


def looks_like_bot_block(body: str, content_type: str) -> bool:
    head = body[:4000].lower()
    return any(
        marker in head
        for marker in (
            "incapsula",
            "_incapsula_resource",
            "request unsuccessful",
            "access denied",
            "bot detection",
            "captcha",
        )
    ) and ("text/html" in content_type or "<html" in head or "<!doctype" in head)


class LinkParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.links: list[dict[str, str]] = []
        self.iframes: list[str] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {name: value or "" for name, value in attrs}
        if tag == "a":
            self._href = attrs_dict.get("href")
            self._text = []
        elif tag == "iframe" and attrs_dict.get("src"):
            self.iframes.append(absolute_url(self.base_url, attrs_dict["src"]))

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append({"url": absolute_url(self.base_url, self._href), "label": clean_text(" ".join(self._text))})
            self._href = None
            self._text = []


def parse_links(raw_html: str, source_url: str) -> LinkParser:
    parser = LinkParser(source_url)
    parser.feed(raw_html)
    parser.close()
    return parser


def link_format(url: str) -> str:
    path = urllib.parse.urlparse(url).path.lower()
    match = re.search(r"\.([a-z0-9]+)$", path)
    return match.group(1) if match else ""


def year_from_text(text: str) -> int | None:
    match = re.search(r"\b(20\d{2})\b", text)
    return int(match.group(1)) if match else None


def date_from_text(text: str) -> str | None:
    months = {
        "january": 1,
        "february": 2,
        "march": 3,
        "april": 4,
        "may": 5,
        "june": 6,
        "july": 7,
        "august": 8,
        "september": 9,
        "october": 10,
        "november": 11,
        "december": 12,
    }
    for match in re.finditer(r"(\d{1,2})[\s-]+([A-Za-z]+)[\s-]+(20\d{2})", text):
        day, month_name, year = match.groups()
        month = months.get(month_name.lower())
        if not month:
            continue
        try:
            return dt.date(int(year), month, int(day)).isoformat()
        except ValueError:
            continue
    return None


def parse_coverage_date(raw_html: str) -> str | None:
    text = clean_text(raw_html)
    match = re.search(r"all the data is as at\s+(\d{1,2}\s+[A-Za-z]+\s+20\d{2})", text, re.I)
    if match:
        return date_from_text(match.group(1))
    return None


def year_from_iso_date(value: str | None) -> int | None:
    if not value:
        return None
    match = re.match(r"(20\d{2})-", value)
    return int(match.group(1)) if match else None


def parse_provider_link(links: list[dict[str, str]]) -> dict[str, Any] | None:
    candidates = []
    for link in links:
        text = f"{link['label']} {link['url']}".lower()
        if "provider" in text and link_format(link["url"]) in {"xlsx", "xls", "csv"}:
            candidates.append(link)
    if not candidates:
        return None
    link = candidates[0]
    label = link["label"] or urllib.parse.unquote(link["url"].rsplit("/", 1)[-1])
    return {
        "label": label,
        "url": link["url"],
        "format": link_format(link["url"]),
        "updated": date_from_text(label),
        "fetch_method": "direct_http",
    }


def parse_layers(links: list[dict[str, str]], iframes: list[str]) -> list[dict[str, Any]]:
    layers: list[dict[str, Any]] = []
    seen: set[str] = set()
    terms = ("featureserver", "mapserver", "layerserver", "arcgis", "geoserver", "wms", "wfs")
    for url in [*iframes, *(link["url"] for link in links)]:
        low = url.lower()
        if any(term in low for term in terms) and url not in seen:
            seen.add(url)
            layers.append({"url": url, "kind": "public_map_layer", "fetch_method": "discovered_from_page"})
    return layers


def parse_connectivity_page(raw_html: str, source_url: str) -> dict[str, Any]:
    parser = parse_links(raw_html, source_url)
    provider_list = parse_provider_link(parser.links)
    coverage_date = parse_coverage_date(raw_html)
    parcel_threshold = None
    if re.search(r"at least\s+50%\s+of the parcel", raw_html, re.I):
        parcel_threshold = "50%"
    map_embed = None
    for iframe in parser.iframes:
        if "googletagmanager" not in iframe.lower():
            map_embed = iframe
            break
    return {
        "status": "ok",
        "source_url": source_url,
        "fetch_method": "direct_http",
        "coverage_date": coverage_date,
        "map": {
            "embed_url": map_embed,
            "public_address_level_data": False,
            "note": "ComCom publishes an interactive map view; address-level/orderability data are not exported by this skill.",
        },
        "provider_list": provider_list,
        "methodology": {
            "provider_supplied": True,
            "parcel_threshold": parcel_threshold,
            "update_cadence": "annual",
            "practical_availability_note": "Coverage indicates provider-supplied public coverage, not guaranteed orderability at a specific address.",
        },
        "layers": parse_layers(parser.links, parser.iframes),
    }


def report_priority(item: dict[str, Any]) -> int:
    label = str(item.get("label", "")).lower()
    if item.get("format") == "pdf" and "monitoring" in label and "infographic" not in label and "summary" not in label:
        return 0
    if item.get("format") == "pdf":
        return 1
    return 2


def parse_annual_reports(raw_html: str, source_url: str) -> list[dict[str, Any]]:
    parser = parse_links(raw_html, source_url)
    reports: list[dict[str, Any]] = []
    seen: set[str] = set()
    for link in parser.links:
        text = f"{link['label']} {link['url']}"
        fmt = link_format(link["url"])
        if fmt not in {"pdf", "xlsx", "xls"}:
            continue
        if not re.search(r"(telecommunications|questionnaire|monitoring)", text, re.I):
            continue
        year = year_from_text(text)
        if not year or link["url"] in seen:
            continue
        seen.add(link["url"])
        reports.append(
            {
                "year": year,
                "label": link["label"] or urllib.parse.unquote(link["url"].rsplit("/", 1)[-1]),
                "url": link["url"],
                "format": fmt,
                "release_date": date_from_text(text),
                "fetch_method": "direct_http",
            }
        )
    reports.sort(key=lambda item: (-item["year"], report_priority(item), item["label"]))
    return reports


def resolve_xlsx_target(target: str, members: set[str], *, source_url: str | None = None) -> str:
    cleaned = target.strip().replace("\\", "/")
    if not cleaned:
        raise SkillError("XLSX workbook relationship target is empty.", code="schema_error", source_url=source_url)
    if cleaned.startswith("/"):
        candidate = posixpath.normpath(cleaned.lstrip("/"))
        if candidate in {"", "."} or candidate.startswith("../") or candidate == "..":
            raise SkillError(f"Invalid XLSX worksheet target: {target}", code="schema_error", source_url=source_url)
        return candidate
    rel_candidate = posixpath.normpath(posixpath.join("xl", cleaned))
    if rel_candidate in members:
        return rel_candidate
    direct_candidate = posixpath.normpath(cleaned)
    if direct_candidate in members and not (direct_candidate.startswith("../") or direct_candidate == ".."):
        return direct_candidate
    if rel_candidate in {"", "."} or rel_candidate.startswith("../") or rel_candidate == "..":
        raise SkillError(f"Invalid XLSX worksheet target: {target}", code="schema_error", source_url=source_url)
    return rel_candidate


def first_worksheet_rows(
    xlsx_bytes: bytes,
    limit: int = 100,
    *,
    source_url: str | None = None,
) -> list[dict[str, str]]:
    if limit <= 0:
        raise SkillError("--limit must be at least 1.", code="invalid_input", source_url=source_url)
    try:
        with zipfile.ZipFile(BytesIO(xlsx_bytes)) as zf:
            members = set(zf.namelist())
            shared = read_shared_strings(zf)
            workbook = ET.fromstring(zf.read("xl/workbook.xml"))
            first_sheet = workbook.find("a:sheets/a:sheet", XLSX_NS)
            if first_sheet is None:
                raise SkillError(
                    "XLSX workbook contains no worksheet entries.",
                    code="schema_error",
                    source_url=source_url,
                )
            rel_id = first_sheet.attrib.get(OFFICE_REL)
            if not rel_id:
                raise SkillError(
                    "XLSX first worksheet is missing a relationship id.",
                    code="schema_error",
                    source_url=source_url,
                )
            rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            target = None
            for rel in rels:
                if rel.attrib.get("Id") == rel_id:
                    target = rel.attrib.get("Target")
                    break
            if not target:
                raise SkillError(
                    f"XLSX workbook relationship {rel_id!r} has no worksheet target.",
                    code="schema_error",
                    source_url=source_url,
                )
            sheet_path = resolve_xlsx_target(target, members, source_url=source_url)
            rows = parse_sheet_rows(zf.read(sheet_path), shared)
    except SkillError:
        raise
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ET.ParseError, KeyError, UnicodeDecodeError, zlib.error) as exc:
        raise SkillError(
            f"Invalid or corrupt XLSX provider workbook: {exc}",
            code="schema_error",
            source_url=source_url,
        ) from exc
    if not rows:
        raise SkillError(
            "XLSX first worksheet contains no rows.",
            code="schema_error",
            source_url=source_url,
        )
    header_index = 0
    for idx, row in enumerate(rows[:10]):
        populated = [cell for cell in row if cell]
        if len(populated) >= 2:
            header_index = idx
            break
    headers = [value or f"column_{idx + 1}" for idx, value in enumerate(rows[header_index])]
    records: list[dict[str, str]] = []
    for row in rows[header_index + 1 :]:
        if not any(row):
            continue
        record = {headers[idx]: row[idx] if idx < len(row) else "" for idx in range(len(headers))}
        records.append(record)
        if len(records) >= limit:
            break
    if not records:
        raise SkillError(
            "XLSX first worksheet contains no data rows.",
            code="schema_error",
            source_url=source_url,
        )
    return records


def read_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    try:
        root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    strings: list[str] = []
    for item in root.findall("a:si", XLSX_NS):
        parts = [node.text or "" for node in item.findall(".//a:t", XLSX_NS)]
        strings.append(clean_text("".join(parts)))
    return strings


def percent_styles(zf: zipfile.ZipFile) -> set[str]:
    """Ids of the cell styles that show a number as a percentage."""
    if "xl/styles.xml" not in zf.namelist():
        return set()
    root = ET.fromstring(zf.read("xl/styles.xml"))
    formats = {"9": "0%", "10": "0.00%"}  # built into Excel, so never listed in the file
    formats.update({n.attrib.get("numFmtId", ""): n.attrib.get("formatCode", "") for n in root.findall("a:numFmts/a:numFmt", XLSX_NS)})
    return {str(i) for i, style in enumerate(root.findall("a:cellXfs/a:xf", XLSX_NS)) if "%" in formats.get(style.attrib.get("numFmtId", ""), "")}


def parse_sheet_rows(sheet_xml: bytes, shared: list[str], percent: set[str] | None = None) -> list[list[str]]:
    root = ET.fromstring(sheet_xml)
    rows: list[list[str]] = []
    for row_node in root.findall(".//a:sheetData/a:row", XLSX_NS):
        row: list[str] = []
        for cell in row_node.findall("a:c", XLSX_NS):
            ref = cell.attrib.get("r", "")
            col = column_index(ref)
            while len(row) < col:
                row.append("")
            value = cell_value(cell, shared)
            if value and cell.attrib.get("t", "n") == "n" and cell.attrib.get("s", "0") in (percent or ()):
                value += PERCENT_MARK
            row.append(value)
        rows.append(row)
    return rows


def column_index(cell_ref: str) -> int:
    letters = re.sub(r"[^A-Z]", "", cell_ref.upper())
    total = 0
    for char in letters:
        total = total * 26 + (ord(char) - ord("A") + 1)
    return max(total - 1, 0)


def cell_value(cell: ET.Element, shared: list[str]) -> str:
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        return clean_text("".join(node.text or "" for node in cell.findall(".//a:t", XLSX_NS)))
    value_node = cell.find("a:v", XLSX_NS)
    if value_node is None or value_node.text is None:
        return ""
    value = value_node.text
    if cell_type == "s":
        try:
            return shared[int(value)]
        except (ValueError, IndexError):
            return value
    return clean_text(value)


def annual_reports() -> list[dict[str, Any]]:
    raw_html, final_url = fetch_text(ANNUAL_REPORT_URL)
    return parse_annual_reports(raw_html, final_url)


def connectivity_metadata() -> dict[str, Any]:
    raw_html, final_url = fetch_text(CONNECTIVITY_URL)
    metadata = parse_connectivity_page(raw_html, final_url)
    metadata["fetched_at"] = fetched_at()
    metadata["map_data_year"] = year_from_iso_date(metadata.get("coverage_date"))
    metadata["current_map_only"] = True
    return metadata


def report_for_year(year: int) -> dict[str, Any] | None:
    reports = annual_reports()
    exact = [item for item in reports if item["year"] == year and item["format"] == "pdf"]
    if exact:
        return exact[0]
    fallback = [item for item in reports if item["year"] == year]
    return fallback[0] if fallback else None


def year_context(metadata: dict[str, Any], requested_year: int) -> dict[str, Any]:
    map_year = metadata.get("map_data_year")
    supported = map_year == requested_year
    return {
        "requested_year": requested_year,
        "map_data_year": map_year,
        "current_map_only": True,
        "year_supported_for_map": supported,
        "year_note": (
            "ComCom's public connectivity map is a current point-in-time map. "
            f"The fetched map data year is {map_year}; annual report links can cover older years."
            if map_year and not supported
            else "Requested year matches the current public connectivity map data year."
        ),
    }


def emit(payload: dict[str, Any], json_flag: bool) -> None:
    if json_flag:
        try:
            print(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False))
        except ValueError as exc:
            raise SkillError(f"Refusing to emit non-finite JSON payload: {exc}", code="schema_error") from exc
    else:
        print_human(payload)


def print_human(payload: dict[str, Any]) -> None:
    command = payload.get("command")
    print(f"ComCom connectivity map: {payload.get('status', 'unknown')}")
    if payload.get("source_url"):
        print(f"  Source: {payload['source_url']}")
    if command == "list-years":
        for item in payload.get("years", []):
            print(f"  {item['year']}: {item['label']} ({item['format']})")
    elif command == "coverage-summary":
        print(f"  Coverage date: {payload.get('coverage_date') or 'unknown'}")
        print(f"  Map: {payload.get('map', {}).get('embed_url') or 'not found'}")
        if payload.get("annual_report"):
            print(f"  Annual report: {payload['annual_report']['url']}")
    elif command == "providers":
        provider = payload.get("provider_list") or {}
        print(f"  Provider list: {provider.get('url') or 'not found'}")
        if payload.get("provider_error"):
            print(f"  {payload['provider_error']}")
            print(f"  {payload['note']}")
            print(f"  Showing {payload['count']} of {payload['total']}")
        for row in payload.get("providers", []):
            print("  - " + "; ".join(f"{k}: {v}" for k, v in row.items() if v))
    elif command == "series":
        print(f"  Published {payload['published']}; latest figure {payload['latest_data'] or 'none in the years asked for'}. {payload['period_note']}")
        for item in payload["series"]:
            print(f"  {item['code']} {item['statistic']} ({item['unit']})")
            for value in item["values"]:
                shown = value["missing_reason"] if value["value"] is None else f"{value['value']:,}"
                print(f"    {value['year']}: {shown}")
            for note in (item.get("unit_note"), item["notes"]):
                if note:
                    print(f"    Note: {note}")
        for line in [*(f"WARNING: {w}" for w in payload["warnings"]), payload.get("code_note")]:
            if line:
                print(f"  {line}")
        if payload.get("range_note"):
            print(f"  {payload['range_note']}")
        if payload["returned"] < payload["total"]:
            print(f"  Showing {payload['returned']} of {payload['total']} series; raise --limit for the rest.")
        print(f"  Retrieved {payload['retrieved_at']}. {payload['licence']}")
    elif command == "layer-metadata":
        if payload.get("layers"):
            for layer in payload["layers"]:
                print(f"  {layer['url']} ({layer.get('kind', 'layer')})")
        else:
            print("  No public downloadable map layers discovered on the ComCom page.")


# --- telecommunications industry questionnaire workbooks ---------------------

SERIES_TOPICS: dict[str, tuple[str, ...]] = {
    "broadband": ("A-S15", "A-S16", "A-S12.5", "A-S14", "A-S11"),
    "fibre": ("A-S15", "A-S4.1", "A-S4.6", "A-S4.2"),
    "copper": ("A-S16", "A-S16.1", "A-S16.2"),
    "wireless": ("A-S12.5", "A-S16.3", "A-S16.3.1", "A-S16.3.2"),
    "satellite": ("A-S14",),
    "cable": ("A-S11",),
    "mobile": ("B-S1.1", "B-S2.1", "B-S3.1", "C-S3"),
    "3g": ("B-NC3.1", "B-NC3.2"),
    "4g": ("B-NC4.1", "B-NC4.2"),
    "5g": ("B-NC5.1", "B-NC5.2"),
    "data": ("A-T1", "B-T1.3", "B-T2.3", "B-T3.3"),
}
PERCENT_MARK = "\0%"  # added to a number the sheet shows as a percentage: 0.6 there reads 60%
YEAR_HEADER = re.compile(r"(?:19|20)\d{2}/\d{2}")


def workbook_link(raw_html: str, source_url: str, pattern: str) -> dict[str, str]:
    """Newest workbook on the annual report page whose file name matches pattern."""
    found = []
    for link in parse_links(raw_html, source_url).links:
        name = urllib.parse.unquote(link["url"].rsplit("/", 1)[-1])
        if link_format(link["url"]) == "xlsx" and re.search(pattern, name, re.I):
            found.append({"url": link["url"], "label": name, "published": date_from_text(name) or ""})
    if not found:
        raise SkillError(
            "The questionnaire workbook link was not found on the ComCom annual monitoring page.",
            code="schema_error",
            source_url=source_url,
        )
    return max(found, key=lambda item: item["published"])


def workbook_sheets(body: bytes, source_url: str) -> dict[str, list[list[str]]]:
    try:
        with zipfile.ZipFile(BytesIO(body)) as zf:
            members = set(zf.namelist())
            shared = read_shared_strings(zf)
            percent = percent_styles(zf)
            targets = {
                rel.attrib.get("Id"): rel.attrib.get("Target", "")
                for rel in ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            }
            sheets = {}
            for sheet in ET.fromstring(zf.read("xl/workbook.xml")).findall("a:sheets/a:sheet", XLSX_NS):
                target = resolve_xlsx_target(
                    targets.get(sheet.attrib.get(OFFICE_REL), ""), members, source_url=source_url
                )
                sheets[sheet.attrib.get("name", "").strip()] = parse_sheet_rows(zf.read(target), shared, percent)
            return sheets
    except (zipfile.BadZipFile, ET.ParseError, KeyError, UnicodeDecodeError, zlib.error) as exc:
        raise SkillError(
            f"Invalid or corrupt questionnaire workbook: {exc}", code="schema_error", source_url=source_url
        ) from exc


def questionnaire_respondents(sheets: dict[str, list[list[str]]], source_url: str) -> list[dict[str, str]]:
    """Company names listed under 'Sheet X respondents' at the foot of each sheet."""
    providers: dict[str, dict[str, Any]] = {}
    for sheet_name, rows in sheets.items():
        listing = False
        for row in rows:
            texts = [cell.strip() for cell in row if cell.strip()]
            if not texts:
                continue
            if re.match(r"sheet [a-f] respondents", texts[0], re.I):
                listing = True
                continue
            if not listing:
                continue
            if len(texts) != 1 or len(texts[0]) > 60:
                break
            entry = providers.setdefault(texts[0].casefold(), {"Provider": texts[0], "sheets": []})
            entry["sheets"].append(re.sub(r"^([A-F])\s*-\s*", r"\1 - ", sheet_name))
    if not providers:
        raise SkillError(
            "No respondent list found in the questionnaire workbook.", code="schema_error", source_url=source_url
        )
    return [
        {"Provider": item["Provider"], "Questionnaire sections": "; ".join(item["sheets"])}
        for _, item in sorted(providers.items())
    ]


def respondents_fallback() -> tuple[list[dict[str, str]], dict[str, str]]:
    raw_html, final_url = fetch_text(ANNUAL_REPORT_URL)
    link = workbook_link(raw_html, final_url, r"^20\d{2}-telecommunications?-industry-questionnaire")
    body, book_url, _ = fetch_bytes(link["url"], timeout=30)
    return questionnaire_respondents(workbook_sheets(body, book_url), book_url), link


NOT_PUBLISHED = "not published for this year"


def series_value(raw: str) -> tuple[float | int | None, str | None]:
    """Return (number, None), or (None, reason) when the cell holds no number."""
    text = raw.removesuffix(PERCENT_MARK).strip()
    if not text:
        return None, NOT_PUBLISHED
    try:
        number = float(text)
    except ValueError:
        return None, text
    if not math.isfinite(number):
        return None, text
    return (int(number) if number.is_integer() else number), None


def series_unit(statistic: str, definition: str, values: list[float | int], percent: bool = False) -> str:
    """The sheet has no unit column, so read it from the name, definition and number format, and say so when none tells."""
    low, meaning = statistic.lower(), definition.lower()
    if "coverage by population" in low:
        return "share of population, 0 to 1"
    if "coverage by land" in low:
        return "share of land area, 0 to 1"
    if percent:
        return "share, 0 to 1 (0.38 is 38%)"
    if "percentage" in low or re.match(r"(?:total )?percent", meaning):
        return "share, 0 to 1 (0.38 is 38%)" if all(0 <= v <= 1 for v in values) else "percent"
    if "(in mbps)" in low:
        return "megabits per second (Mbps)"
    if "(gb)" in low:
        return "gigabytes in the year"
    if re.search(r"\(in tb\)|\btb\b|\(tb\)", low):
        return "terabytes in the year"
    if "minutes" in low:
        return "minutes in the year"
    if re.search(r"revenue|investment|payments", low) or re.match(r"(?:[a-z]+ ){0,4}(?:revenue|capital expenditure)\b", meaning):
        return "NZD in the year; see definition for GST"
    counted = r"\b(?:number|quantity|subscribers?|connections?|lines|sim cards?|staff|messages)\b"
    if re.search(counted, f"{low} {meaning}") and all(isinstance(v, int) for v in values):
        return "count as the source defines it"
    return "not stated by the source; see definition"


def parse_series(rows: list[list[str]], source_url: str) -> list[dict[str, Any]]:
    header_at = next(
        (i for i, row in enumerate(rows) if row and row[0].strip() == "Ref" and any(YEAR_HEADER.fullmatch(c.strip()) for c in row)),
        None,
    )
    if header_at is None:
        raise SkillError("Time Series sheet has no Ref/year header row.", code="schema_error", source_url=source_url)
    header = [cell.strip() for cell in rows[header_at]]
    years = [(i, cell) for i, cell in enumerate(header) if YEAR_HEADER.fullmatch(cell)]
    try:
        name_col, def_col, notes_col = (header.index(name) for name in ("Statistic", "Definition", "Notes"))
    except ValueError as exc:
        raise SkillError(f"Time Series columns changed: {exc}", code="schema_error", source_url=source_url) from exc
    records = []
    for row in rows[header_at + 1 :]:
        cell = lambda i: row[i].strip() if i < len(row) else ""  # noqa: E731
        if not cell(0) or not cell(name_col):
            continue
        values, shown_as_percent = [], []
        for index, year in years:
            number, missing = series_value(cell(index))
            if number is not None:
                shown_as_percent.append(cell(index).endswith(PERCENT_MARK))
            values.append({"year": year, "value": number, **({"missing_reason": missing} if missing else {})})
        figures = [v["value"] for v in values if v["value"] is not None]
        percent = bool(figures) and all(shown_as_percent)
        conflict = None
        if percent and not series_unit(cell(name_col), cell(def_col), figures).startswith("share"):
            conflict = "The workbook shows these figures as percentages, but its definition doesn't describe a percentage. Say so when giving them."
        elif any(shown_as_percent) and not percent:
            conflict = "The workbook shows only some of these figures as percentages, so the unit may change between years."
        records.append(
            {
                "code": cell(0),
                "statistic": cell(name_col),
                "unit": series_unit(cell(name_col), cell(def_col), figures, percent),
                **({"unit_note": conflict} if conflict else {}),
                "definition": cell(def_col),
                "notes": cell(notes_col) or None,
                "values": values,
            }
        )
    return records


def cmd_series(args: argparse.Namespace) -> int:
    if args.limit <= 0:
        raise SkillError("--limit must be at least 1.", code="invalid_input")
    if args.from_year is not None and not 2005 <= args.from_year <= 2100:
        raise SkillError("--from must be a year from 2005, e.g. 2020.", code="invalid_input")
    raw_html, final_url = fetch_text(ANNUAL_REPORT_URL)
    link = workbook_link(raw_html, final_url, r"^time-series-of-telecommunications")
    body, book_url, _ = fetch_bytes(link["url"], timeout=30)
    sheets = workbook_sheets(body, book_url)
    if "Time Series" not in sheets:
        raise SkillError("Workbook has no 'Time Series' sheet.", code="schema_error", source_url=book_url)
    records = parse_series(sheets["Time Series"], book_url)
    if args.code:
        chosen = [r for r in records if r["code"].casefold() == args.code.strip().casefold()]
        if not chosen:
            raise SkillError(f"No series has the code {args.code!r}. Try series --search TEXT.", code="invalid_input")
    elif args.search:
        needle = args.search.strip().casefold()
        chosen = [r for r in records if needle and needle in r["statistic"].casefold()]
        if not chosen:
            raise SkillError(f"No series name contains {args.search!r}.", code="invalid_input")
    else:
        codes = SERIES_TOPICS[args.topic]
        chosen = [r for code in codes for r in records if r["code"] == code]
        absent = [code for code in codes if not any(r["code"] == code for r in chosen)]
        if absent:
            raise SkillError(
                f"The workbook no longer has series {', '.join(absent)} for topic {args.topic}.",
                code="schema_error",
                source_url=book_url,
            )
    first, latest = chosen[0]["values"][0]["year"], chosen[0]["values"][-1]["year"]
    if args.from_year is not None:
        for record in chosen:
            record["values"] = [v for v in record["values"] if int(v["year"][:4]) + 1 >= args.from_year]
        if not chosen[0]["values"]:
            raise SkillError(f"The latest year published is {latest}.", code="invalid_input")
    total = len(chosen)
    shown = chosen[: args.limit]
    warnings = []
    for record in shown:
        dated = [v["year"] for v in record["values"] if v["value"] is not None]
        record["latest_data"] = dated[-1] if dated else None
        name = f"{record['code']} {record['statistic']}"
        if not dated:
            warnings.append(f"{name}: no figure in the years asked for ({record['values'][-1]['missing_reason']})")
            continue
        if dated[-1] != latest:
            warnings.append(f"{name}: no figure after {dated[-1]} ({record['values'][-1]['missing_reason']})")
        # Blank years before a series starts are only a gap when those years were asked for.
        gaps = [v for v in record["values"] if v["value"] is None and v["year"] < dated[-1]
                and (args.from_year is not None or v["year"] > dated[0] or v["missing_reason"] != NOT_PUBLISHED)]
        if gaps:
            reasons = dict.fromkeys(v["missing_reason"] for v in gaps)
            warnings.append(f"{name}: no figure for {', '.join(v['year'] for v in gaps)} ({'; '.join(reasons)})")
    # Looked for in the whole workbook: a search by name can show only one of the series that share a code.
    repeated = {code: names for code in sorted({r["code"] for r in shown}) if len(names := [r["statistic"] for r in records if r["code"] == code]) > 1}
    early = args.from_year is not None and args.from_year < int(first[:4]) + 1
    payload = {
        "status": "ok",
        "command": "series",
        "topic": None if args.code or args.search else args.topic,
        "source_url": book_url,
        "publisher": "Commerce Commission",
        "licence": LICENCE,
        "retrieved_at": fetched_at().replace("+00:00", "Z"),
        "published": link["published"] or None,
        "latest_data": max((r["latest_data"] for r in shown if r["latest_data"]), default=None),
        "workbook_latest_year": latest,
        "period_note": "Years end 30 June; subscriber counts are as at 30 June. Most answers are rounded by the source.",
        "note": "National totals only. Codes and definitions change between years, so read notes. 'Confidential' is the source's word for a withheld value.",
        "total": total,
        "returned": min(total, args.limit),
        "complete": total <= args.limit and not early and not warnings,
        "warnings": warnings,
        **({"code_note": "The source uses the same code for different series, so go by the name: "
                          + "; ".join(f"{code} is {' and '.join(repr(name) for name in names)}" for code, names in repeated.items())} if repeated else {}),
        **({"range_note": f"INCOMPLETE: the workbook starts at {first}, so earlier years asked for are not in the answer."} if early else {}),
        "series": shown,
    }
    emit(payload, args.json)
    return 0


def cmd_list_years(args: argparse.Namespace) -> int:
    reports = annual_reports()
    if not reports:
        raise SkillError(
            "No annual telecommunications monitoring reports were discovered on the ComCom page.",
            code="schema_error",
            source_url=ANNUAL_REPORT_URL,
        )
    years: dict[int, dict[str, Any]] = {}
    for item in reports:
        years.setdefault(item["year"], item)
    payload = {
        "status": "ok",
        "command": "list-years",
        "source_url": ANNUAL_REPORT_URL,
        "fetch_method": "direct_http",
        "years": [years[year] for year in sorted(years, reverse=True)],
    }
    emit(payload, args.json)
    return 0


def cmd_coverage_summary(args: argparse.Namespace) -> int:
    metadata = connectivity_metadata()
    payload = {
        **metadata,
        "command": "coverage-summary",
        **year_context(metadata, args.year),
        "annual_report": report_for_year(args.year),
        "coverage_table_status": "report_pdf_linked",
        "coverage_table_note": "The public page links annual monitoring PDFs; this stdlib CLI does not text-extract PDF tables.",
    }
    emit(payload, args.json)
    return 0


def cmd_providers(args: argparse.Namespace) -> int:
    if args.limit <= 0:
        raise SkillError("--limit must be at least 1.", code="invalid_input")
    metadata = connectivity_metadata()
    context = year_context(metadata, args.year)
    provider = metadata.get("provider_list")
    rows: list[dict[str, str]] = []
    if not context["year_supported_for_map"]:
        provider_status = "year_not_available"
    else:
        if not (provider and provider.get("url")):
            raise SkillError(
                "No provider-list workbook link found on the ComCom connectivity map page.",
                code="schema_error",
                source_url=CONNECTIVITY_URL,
            )
        try:
            body, final_url, content_type = fetch_bytes(provider["url"])
        except SkillError as exc:
            if exc.code != "dead_link":
                raise
            return emit_respondents(args, context, provider, exc)
        if looks_like_bot_block(body[:4096].decode("utf-8", "replace"), content_type):
            raise SkillError(
                f"{final_url} returned an Incapsula/bot-challenge page instead of the provider workbook.",
                code="blocked_by_upstream",
                source_url=final_url,
            )
        if provider.get("format") != "xlsx":
            raise SkillError(
                f"Unsupported provider workbook format: {provider.get('format') or 'unknown'}",
                code="schema_error",
                source_url=final_url,
            )
        rows = first_worksheet_rows(body, limit=args.limit, source_url=final_url)
        provider_status = "ok"
    payload = {
        "status": provider_status,
        "command": "providers",
        **context,
        "source_url": CONNECTIVITY_URL,
        "fetch_method": "direct_http",
        "provider_list": provider,
        "provider_fetch_status": provider_status,
        "provider_error": None,
        "providers": rows,
        "count": len(rows),
        "note": "Provider rows come from ComCom's public provider list workbook; this is not an address-level availability export.",
    }
    emit(payload, args.json)
    return 0


def emit_respondents(
    args: argparse.Namespace, context: dict[str, Any], provider: dict[str, Any], cause: SkillError
) -> int:
    """ComCom links a provider list its server no longer has; use the names in its questionnaire."""
    try:
        rows, link = respondents_fallback()
    except SkillError as exc:
        raise SkillError(f"{cause}; the questionnaire fallback also failed: {exc}", code=cause.code, source_url=cause.source_url) from exc
    payload = {
        "status": "partial",
        "command": "providers",
        **context,
        "source_url": link["url"],
        "source_page_url": ANNUAL_REPORT_URL,
        "retrieved_at": fetched_at().replace("+00:00", "Z"),
        "published": link["published"] or None,
        "licence": LICENCE,
        "fetch_method": "direct_http",
        "provider_list": provider,
        "provider_fetch_status": "missing_at_source",
        "provider_error": "ComCom's map page still links its provider list, but the file is no longer on ComCom's server.",
        "provider_source": "questionnaire_respondents",
        "providers": rows[: args.limit],
        "count": min(len(rows), args.limit),
        "total": len(rows),
        "note": (
            "These are the companies ComCom names as respondents to its annual industry questionnaire, not the map's own "
            "provider list. The two can differ, so a name missing here is not proof the company is absent from the map."
        ),
    }
    emit(payload, args.json)
    return 0


def cmd_layer_metadata(args: argparse.Namespace) -> int:
    metadata = connectivity_metadata()
    layers = metadata.get("layers", [])
    context = year_context(metadata, args.year)
    status = "year_not_available" if not context["year_supported_for_map"] else ("ok" if layers else "not_discovered")
    payload = {
        "status": status,
        "command": "layer-metadata",
        **context,
        "source_url": CONNECTIVITY_URL,
        "fetch_method": "direct_http",
        "map": metadata.get("map"),
        "layers": layers,
        "note": "Only public map/GIS layer URLs directly discoverable from ComCom's page are reported.",
    }
    emit(payload, args.json)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspect ComCom Telecommunications Connectivity Map public metadata and source caveats."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_years = sub.add_parser("list-years", help="list annual telecommunications monitoring report years")
    p_years.add_argument("--json", action="store_true", help="emit JSON")
    p_years.set_defaults(func=cmd_list_years)

    p_summary = sub.add_parser("coverage-summary", help="summarise map coverage metadata and annual report source")
    p_summary.add_argument("--year", type=int, required=True, help="report year, e.g. 2025")
    p_summary.add_argument("--json", action="store_true", help="emit JSON")
    p_summary.set_defaults(func=cmd_coverage_summary)

    p_providers = sub.add_parser("providers", help="inspect provider-list workbook metadata and preview rows")
    p_providers.add_argument("--year", type=int, required=True, help="coverage/report year, e.g. 2025")
    p_providers.add_argument("--limit", type=int, default=50, help="max workbook rows to preview")
    p_providers.add_argument("--json", action="store_true", help="emit JSON")
    p_providers.set_defaults(func=cmd_providers)

    p_series = sub.add_parser("series", help="national broadband and mobile numbers by year, 2005/06 onwards")
    pick = p_series.add_mutually_exclusive_group()
    pick.add_argument("--topic", choices=sorted(SERIES_TOPICS), default="broadband", help="group of headline series")
    pick.add_argument("--code", help="one source series code, e.g. A-S14")
    pick.add_argument("--search", help="words in the series name, e.g. 'eSIM'")
    p_series.add_argument("--from", dest="from_year", type=int, help="first year to show, by the June it ends in, e.g. 2020 for 2019/20")
    p_series.add_argument("--limit", type=int, default=25, help="max series to return")
    p_series.add_argument("--json", action="store_true", help="emit JSON")
    p_series.set_defaults(func=cmd_series)

    p_layers = sub.add_parser("layer-metadata", help="report discoverable public map layer URLs, if any")
    p_layers.add_argument("--year", type=int, required=True, help="coverage/report year, e.g. 2025")
    p_layers.add_argument("--json", action="store_true", help="emit JSON")
    p_layers.set_defaults(func=cmd_layer_metadata)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except SkillError as exc:
        payload = {"status": exc.code, "error": exc.code, "message": str(exc), "source_url": exc.source_url}
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False), file=sys.stderr)
        else:
            print(f"comcom-connectivity-map: {exc}", file=sys.stderr)
        return exit_code_for_error(exc.code)


if __name__ == "__main__":
    raise SystemExit(main())
