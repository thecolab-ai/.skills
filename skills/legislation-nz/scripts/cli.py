#!/usr/bin/env python3
"""Query official New Zealand legislation sources.

The keyless path uses legislation.govt.nz HTML/XML format URLs. The PCO
developer API is supported for search when LEGISLATION_NZ_API_KEY is set.
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import html
import json
import os
import pathlib
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
import zoneinfo
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE_URL = "https://www.legislation.govt.nz"
API_BASE_URL = "https://api.legislation.govt.nz"
UA = "thecolab-ai/legislation-nz-skill (+https://github.com/thecolab-ai/.skills)"
DEFAULT_TIMEOUT = 10
DEFAULT_LIMIT = 10
MAX_LIMIT = 100
ALLOWED_HOSTS = {
    "api.legislation.govt.nz",
    "catalogue.data.govt.nz",
    "www.legislation.govt.nz",
}

TYPE_ALIASES = {
    "act": "act",
    "acts": "act",
    "bill": "bill",
    "bills": "bill",
    "regulation": "secondary-legislation",
    "regulations": "secondary-legislation",
    "secondary": "secondary-legislation",
    "secondary-legislation": "secondary-legislation",
    "secondary_legislation": "secondary-legislation",
}

API_TYPE = {
    "act": "act",
    "bill": "bill",
    "secondary-legislation": "secondary_legislation",
}


REF_TYPES = ["act", "bill", "regulation", "secondary-legislation"]
DEFAULT_SUBTYPE = {"act": "public", "bill": "government", "secondary-legislation": "pco-drafted"}
AGENCY_SUBTYPE = "agency-drafted"
AGENCY_NOTE = (
    "Published by the agency, not the Parliamentary Counsel Office. legislation.govt.nz lists it in a pilot service and "
    "says some data may be missing or incorrect; it holds no text here, so read the rule at the agency link. "
    "An 'in force' label in this list is not proof the rule is current: older editions can stay listed as in force."
)


class CliError(RuntimeError):
    def __init__(self, message: str, *, code: str = "error", source_url: str | None = None):
        super().__init__(message)
        self.code = code
        self.source_url = source_url


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def nz_today() -> dt.date:
    try:
        return dt.datetime.now(zoneinfo.ZoneInfo("Pacific/Auckland")).date()
    except zoneinfo.ZoneInfoNotFoundError:
        return dt.datetime.now(dt.timezone(dt.timedelta(hours=12))).date()


def normalise_text(value: Any) -> str:
    text = html.unescape(str(value or "")).replace("\xa0", " ")
    text = re.sub(r"<script\b[^>]*>.*?</script>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<style\b[^>]*>.*?</style>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def to_absolute(url_or_path: str) -> str:
    return urllib.parse.urljoin(BASE_URL, html.unescape(url_or_path))


def clamp_limit(limit: int) -> int:
    if limit < 1:
        return 1
    return min(limit, MAX_LIMIT)


def parse_iso_or_none(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    value = value.strip()
    try:
        if value.endswith("Z"):
            value = value[:-1] + "+00:00"
        return dt.datetime.fromisoformat(value)
    except ValueError:
        return None


def nz_date_to_iso(value: str | None) -> str | None:
    if not value:
        return None
    clean = normalise_text(value)
    clean = re.sub(r"\s*\(.*?\)\s*$", "", clean)
    for fmt in ("%d %B %Y", "%d %b %Y"):
        try:
            return dt.datetime.strptime(clean, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def fetch_bytes(
    url: str,
    *,
    timeout: int = DEFAULT_TIMEOUT,
    accept: str = "text/html,application/xml,application/json,*/*;q=0.8",
    method: str = "GET",
    extra_headers: dict[str, str] | None = None,
) -> tuple[bytes, str, str]:
    headers = {"Accept-Language": "en-NZ,en;q=0.9"}
    if extra_headers:
        headers.update(extra_headers)
    try:
        body, content_type, final_url = nzfetch.fetch_bytes(
            url,
            timeout=timeout,
            accept=accept,
            headers=headers,
            method=method,
            allowed_hosts=ALLOWED_HOSTS,
        )
        return body, final_url, content_type
    except nzfetch.Blocked as exc:
        text = str(exc).lower()
        code = "upstream_bot_protection" if ("robot" in text or "incapsula" in text or "challenge" in text) else "upstream_blocked"
        raise CliError(f"network error contacting upstream. {exc}", code=code, source_url=url) from exc
    except nzfetch.FetchError as exc:
        text = str(exc)
        if "401" in text and "api.legislation.govt.nz" in url:
            raise CliError(
                "PCO developer API key is required; set LEGISLATION_NZ_API_KEY or use --source web where supported",
                code="api_key_required",
                source_url=url,
            ) from exc
        if "429" in text:
            raise CliError("upstream rate limit returned HTTP 429", code="upstream_rate_limited", source_url=url) from exc
        if re.search(r"\bHTTP 404\b", text):
            raise CliError(f"not found on the source site. {exc}", code="not_found", source_url=url) from exc
        raise CliError(f"upstream fetch failed. {exc}", code="upstream_http", source_url=url) from exc


def fetch_text(url: str, *, timeout: int = DEFAULT_TIMEOUT, accept: str = "text/html,*/*;q=0.8") -> tuple[str, str]:
    body, final_url, _ = fetch_bytes(url, timeout=timeout, accept=accept)
    return body.decode("utf-8", errors="replace"), final_url


def fetch_json(
    url: str,
    *,
    timeout: int = DEFAULT_TIMEOUT,
    method: str = "GET",
    extra_headers: dict[str, str] | None = None,
) -> tuple[dict[str, Any], str]:
    body, final_url, _ = fetch_bytes(
        url,
        timeout=timeout,
        accept="application/json,*/*;q=0.8",
        method=method,
        extra_headers=extra_headers,
    )
    try:
        return json.loads(body.decode("utf-8")), final_url
    except json.JSONDecodeError as exc:
        raise CliError("upstream returned non-JSON data", code="upstream_parse_error", source_url=final_url) from exc


def type_from_user(value: str | None) -> str | None:
    if not value:
        return None
    key = value.strip().lower().replace("_", "-")
    if key not in TYPE_ALIASES:
        raise CliError(f"unsupported legislation type: {value}", code="bad_input")
    return TYPE_ALIASES[key]


def split_legislation_path(url_or_path: str) -> dict[str, str] | None:
    parsed = urllib.parse.urlsplit(url_or_path)
    path = parsed.path if parsed.scheme else url_or_path
    parts = [urllib.parse.unquote(p) for p in path.strip("/").split("/") if p]
    if len(parts) < 4 or parts[0] not in {"act", "bill", "secondary-legislation", "amendment-paper"}:
        return None

    version = "latest"
    language = "en"
    if len(parts) >= 6 and parts[4] == "en":
        language = parts[4]
        version = parts[5]
    elif len(parts) >= 5:
        version = parts[4]

    version = re.sub(r"\.(xml|html|pdf)$", "", version)
    return {
        "type": parts[0],
        "subtype": parts[1],
        "year": parts[2],
        "number": parts[3],
        "language": language,
        "version": version or "latest",
    }


def parse_ref(raw: str, *, default_type: str = "act", default_subtype: str = "public") -> dict[str, str]:
    raw = raw.strip()
    # "regulation 2020/174", and the series prefixes printed on regulations
    # (SR to 2012, LI 2013-2021, SL from 2022), name the type explicitly.
    prefixed = re.match(r"^(act|bill|regulations?|secondary[-_ ]legislation|SR|LI|SL)\s+(\S.*)$", raw, flags=re.I)
    if prefixed:
        word = prefixed.group(1).lower().replace(" ", "-")
        raw = prefixed.group(2)
        default_type = "secondary-legislation" if word in {"sr", "li", "sl"} else str(type_from_user(word))
        default_subtype = DEFAULT_SUBTYPE[default_type]
    from_path = split_legislation_path(raw)
    if from_path:
        return from_path

    work_match = re.match(
        r"^(act|bill|secondary-legislation|amendment-paper)_([^_]+)_([^_]+)_([^_]+)(?:_en_([^_]+))?$",
        raw,
    )
    if work_match:
        return {
            "type": work_match.group(1),
            "subtype": work_match.group(2),
            "year": work_match.group(3),
            "number": work_match.group(4),
            "language": "en",
            "version": work_match.group(5) or "latest",
        }

    year_number = re.match(r"^(~?\d{4})/([~\w-]+)$", raw)
    if year_number:
        return {
            "type": default_type,
            "subtype": default_subtype,
            "year": year_number.group(1),
            "number": year_number.group(2),
            "language": "en",
            "version": "latest",
            "type_assumed": "" if prefixed or default_type != "act" else "yes",
        }

    raise CliError(
        "legislation reference must be a year/number pair, work_id, version_id, or legislation.govt.nz URL",
        code="bad_input",
    )


def work_id(ref: dict[str, str]) -> str:
    return f"{ref['type']}_{ref['subtype']}_{ref['year']}_{ref['number']}"


def version_id(ref: dict[str, str], as_at: str | None = None) -> str | None:
    version = as_at or ref.get("version")
    if not version or version == "latest":
        return None
    return f"{work_id(ref)}_{ref.get('language', 'en')}_{version}"


def canonical_url(ref: dict[str, str], *, version: str | None = None, fmt: str = "html") -> str:
    version = version or ref.get("version") or "latest"
    base = f"{BASE_URL}/{ref['type']}/{ref['subtype']}/{ref['year']}/{ref['number']}/{ref.get('language', 'en')}"
    if fmt == "xml":
        return f"{base}/{version}.xml/"
    if fmt == "pdf":
        return f"{base}/{version}.pdf"
    return f"{base}/{version}/"


def ref_from_url(url: str) -> dict[str, str] | None:
    return split_legislation_path(url)


def resolve_ref(raw_ref: str, legislation_type: str | None = None) -> dict[str, str]:
    """Parse a reference, applying an explicit --type to bare year/number pairs."""
    kind = type_from_user(legislation_type)
    if not kind:
        return parse_ref(raw_ref)
    ref = parse_ref(raw_ref, default_type=kind, default_subtype=DEFAULT_SUBTYPE[kind])
    if ref["type"] != kind:
        raise CliError(f"--type {legislation_type} does not match the reference {raw_ref}", code="bad_input")
    ref["type_assumed"] = ""
    return ref


def load_xml(
    raw_ref: str, *, version: str | None, timeout: int, legislation_type: str | None = None
) -> tuple[ET.Element, dict[str, str], str]:
    ref = resolve_ref(raw_ref, legislation_type)
    if version:
        ref["version"] = version
    if ref["subtype"] == AGENCY_SUBTYPE:
        raise CliError(
            "this rule is published by an agency and legislation.govt.nz holds no text for it; "
            "run get-act on the same reference for its status and the agency's document link",
            code="text_not_held",
            source_url=canonical_url(ref),
        )
    try:
        return fetch_xml(ref, timeout=timeout)
    except CliError as exc:
        # A bare year/number is read as an Act first. Numbers with no Act are
        # nearly always regulations, so try that before reporting "not found".
        if not (ref.get("type_assumed") and exc.code == "not_found"):
            raise
        regulation = {
            **ref,
            "type": "secondary-legislation",
            "subtype": "pco-drafted",
            "type_assumed": "",
            "type_note": "No public Act was found for this number, so it was read as a regulation.",
        }
        try:
            return fetch_xml(regulation, timeout=timeout)
        except CliError as second:
            if second.code == "not_found":
                raise CliError(
                    f"no public Act or regulation numbered {raw_ref} was found"
                    + (f" with version {ref['version']}" if ref["version"] != "latest" else ""),
                    code="not_found",
                    source_url=exc.source_url,
                ) from second
            raise


def fetch_xml(ref: dict[str, str], *, timeout: int) -> tuple[ET.Element, dict[str, str], str]:
    url = canonical_url(ref, fmt="xml")
    body, final_url, content_type = fetch_bytes(url, timeout=timeout, accept="application/xml,text/xml,*/*;q=0.8")
    if "html" in content_type and b"<act" not in body[:1000].lower():
        raise CliError(
            "upstream returned HTML instead of legislation XML; this may be a bot-protection or not-found page",
            code="upstream_unexpected_html",
            source_url=final_url,
        )
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise CliError("could not parse legislation XML", code="upstream_parse_error", source_url=final_url) from exc
    return root, ref, final_url


def child_text(element: ET.Element, tag: str) -> str | None:
    child = element.find(tag)
    if child is None:
        return None
    return normalise_text(" ".join(child.itertext()))


def element_text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return normalise_text(" ".join(element.itertext()))


def act_metadata(root: ET.Element, ref: dict[str, str], xml_url: str) -> dict[str, Any]:
    as_at = root.attrib.get("date.as.at")
    title = child_text(root, "cover/title") or child_text(root, "cover/cover.title") or child_text(root, "title")
    admin = None
    admin_el = root.find(".//admin-office")
    if admin_el is not None:
        admin = element_text(admin_el)

    resolved_version = as_at if as_at and as_at != "nulldate" else ref.get("version")
    return {
        "title": title,
        "work_id": work_id(ref),
        "version_id": version_id(ref, resolved_version),
        "type": ref["type"],
        "subtype": ref["subtype"],
        "year": root.attrib.get("year") or ref["year"].lstrip("~"),
        "number": root.attrib.get("act.no") or root.attrib.get("reg.no") or root.attrib.get("sr.no") or root.attrib.get("number") or ref["number"].lstrip("~"),
        "as_at": as_at if as_at and as_at != "nulldate" else None,
        "assent": root.attrib.get("date.assent"),
        "terminated": None if root.attrib.get("date.terminated") == "nulldate" else root.attrib.get("date.terminated"),
        "administered_by": admin,
        "type_note": (
            "Read as an Act. A regulation can share this number; pass --type regulation for it."
            if ref.get("type_assumed")
            else ref.get("type_note")
        ),
        "source_url": canonical_url(ref, version=ref.get("version", "latest"), fmt="html"),
        "xml_url": xml_url,
        "pdf_url": canonical_url(ref, version=resolved_version or ref.get("version", "latest"), fmt="pdf"),
    }


def parent_map(root: ET.Element) -> dict[ET.Element, ET.Element]:
    return {child: parent for parent in root.iter() for child in parent}


def deletion_status(element: ET.Element, parents: dict[ET.Element, ET.Element]) -> str | None:
    """The source's own word (repealed, revoked, expired...) for an ended provision.

    The marker can sit on the clause or on the Part, subpart or schedule holding it.
    """
    node: ET.Element | None = element
    while node is not None:
        if node.attrib.get("deletion-status"):
            return node.attrib["deletion-status"].strip().lower()
        node = parents.get(node)
    return None


MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE = rf"(?:\d{{1,2}} (?:{MONTHS}) \d{{4}}|the \d{{1,2}}(?:st|nd|rd|th) day of (?:{MONTHS}),? \d{{4}})"
INSTRUMENT = r"(?:this|these) (?:\w+ )?(?:act|regulations|order|rules|notice|code|instrument|determination|standards|warrant)"
STARTS = r"(?:(?:shall|must|is|are|be|to have|deemed|have) )*(?:(?:comes?|came) into (?:force|operation)|commences?|takes? effect)"
ASSENT = (r"(?:(?:the )?(?:date of (?:the )?|date (?:on|of) which (?:this act|it) receives (?:the )?|"
          r"day on which (?:this act|it) receives (?:the )?))?royal assent")
# A list of provisions and nothing else. Any other word could be a condition or an exception.
PROVISIONS = re.compile(
    r"((?:the|following|provisions?|sections?|subsections?|clauses?|regulations?|rules?|parts?|subparts?|schedules?|paragraphs?|"
    r"items?|of|and|to|in|this act|\d+[a-z]*(?:\([0-9a-z]{1,5}\))*|[a-z]|([a-z])\2|[ivx]+|\([0-9a-z]{1,5}\))(?:\s*[,:;]\s*|\s+|$))+", re.I)
# "Section 10 comes into force ..." states a start; "after this Act comes into force" only refers to one.
START_SENTENCE = re.compile(
    r"(?:^|[.:;]\s+|\b\d+[A-Z]*\s+(?=[A-Z])|\)\s+(?=[A-Z]))(?:(?:Except|Subject|Despite)\b[^.]*?,\s+(?=[a-z]))?"
    rf"(?:[Tt]his|[Tt]hese|The (?:rest|remainder|following|provisions?)|(?:Sub)?[Ss]ections?|(?:Sub)?[Pp]arts?|Schedules?|Clauses?|Regulations?|Rules?)\b"
    rf"(?:(?!\b(?:if|when|before|after|until|once|since|applies|means|date|(?:on|at|from) which)\b)[^.;])*?\b{STARTS}\b")
# A bracketed note on what a provision is about is skipped, unless it names provisions or has wording that could limit the start.
ASIDE = re.compile(
    r" ?\((?![0-9A-Za-z]{1,5}\))(?![^)]*(?:\b(?!(?:19|20)\d\d\b)\d|\b(?:this|(?:sub)?sections?|(?:sub)?parts?|(?:sub)?clauses?|schedules?|regulations?|rules?|"
    r"paragraphs?|provisions?|if|unless|until|when|after|before|from|later|earlier|date|order|force|commenc\w*|start\w*|appoint\w*|"
    r"in relation|so far|extent|only)\b))[^()]*\)", re.I)


def add_period(day: dt.date, count: int, unit: str) -> dt.date:
    if unit in {"day", "week"}:
        return day + dt.timedelta(days=count * (7 if unit == "week" else 1))
    years, month = divmod(day.month - 1 + count * (12 if unit == "year" else 1), 12)
    year = day.year + years
    return dt.date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def start_day(when: str, assent: dt.date | None) -> dt.date | None:
    """The calendar day a start phrase means, or None unless the whole phrase is understood."""
    close_of_day = re.match(r"^(?:on|at) the close of ", when, re.I)
    when = when[close_of_day.end():] if close_of_day else re.sub(r"^on (?:and after )?", "", when, flags=re.I)
    if re.fullmatch(DATE, when, re.I):
        day, month, year = re.findall(rf"\d+|{MONTHS}", when, re.I)
        try:
            start = dt.date(int(year), MONTHS.split("|").index(month.title()) + 1, int(day))
            return start + dt.timedelta(days=1) if close_of_day else start
        except (ValueError, OverflowError):
            return None
    if close_of_day:
        return None
    if not assent:
        return None
    if re.fullmatch(ASSENT, when, re.I):
        return assent
    if re.fullmatch(rf"the day after {ASSENT}", when, re.I):
        return add_period(assent, 1, "day")
    if found := re.fullmatch(rf"(?:(?:the )?(?:date|day) that is )?(\d{{1,3}}) (day|week|month|year)s? after {ASSENT}", when, re.I):
        return add_period(assent, int(found[1]), found[2].lower())
    return None


def commencement_settled(text: str, assent: dt.date | None, today: dt.date) -> bool:
    """True only if every sentence is understood, every start has passed and the whole instrument is accounted for.

    Anything else (an order to be made, a condition, an exception, new wording) is not settled.
    """
    text = ASIDE.sub("", re.sub(r"\s+([,.:;)])", r"\1", normalise_text(text)))
    text = re.sub(rf"({INSTRUMENT}) may be cited as the [^.]*? and (?={STARTS})", r"\1 ", text, flags=re.I)
    text = re.sub(rf",? except that (?=[^,.;:]*{STARTS})|[:;] (?:and )?(?=[^.;:]*{STARTS})", ". ", text)
    # ", and" joins two starts only if one has been stated already; otherwise it ends a list of provisions.
    text = re.sub(rf"({STARTS}[^.]*?), (?:and|but) (?=[^,.;:]*{STARTS})", r"\1. ", text)
    whole, starts, points_to_subsection = 0, 0, False
    for sentence in re.split(r"\.\s+", text.rstrip(".:; ")):
        sentence = re.sub(r"^(?:\(?\d+[A-Z]*\)? (?=[A-Z]))?(?:However, ?\u2014? ?)?", "", sentence.strip(" ,"))
        if re.fullmatch(rf"{INSTRUMENT} (?:may be cited as|is) the [^.]*? (?:Act|Regulations|Order|Rules|Notice) \d{{4}}", sentence, re.I):
            continue
        if re.match(rf"{INSTRUMENT} is divided into parts", sentence, re.I) and not re.search(rf"{STARTS}|{DATE}", sentence, re.I):
            continue
        found = re.fullmatch(rf"(?P<subject>.+?),? {STARTS} (?P<when>[^:]+?)(?:: ?(?P<parts>.+))?", sentence, re.I)
        if not found or (found["parts"] and not PROVISIONS.fullmatch(found["parts"])):
            return False
        subject = found["subject"]
        limited = re.match(r"(?:except as provided (?:in|by)|subject to) subsections? [\d()a-z, ]+?, (?=th)", subject, re.I)
        if limited:
            points_to_subsection, subject = True, subject[limited.end():]
        if re.fullmatch(rf"the (?:rest|remainder) of {INSTRUMENT}", subject, re.I):
            points_to_subsection, is_whole = True, True
        else:
            is_whole = bool(re.fullmatch(INSTRUMENT, subject, re.I))
        if not is_whole and not PROVISIONS.fullmatch(subject):
            return False
        day = start_day(found["when"], assent)
        if day is None or day > today:
            return False
        starts, whole = starts + 1, whole + is_whole
    return whole == 1 and (starts > 1 or not points_to_subsection)


# One start for everything, counted from a day the XML does not give. The label on the whole then settles each part.
SINGLE_START = (rf"(?:\d+ )?{INSTRUMENT} {STARTS} (?:on )?(?:the (?:day|\d+(?:st|nd|rd|th) day)|\d+ days) after ")
PUBLISHED = (r"(?:the )?(?:date|day) (?:of (?:its|their) (?:notification|publication)|(?:on|of) which (?:it is|they are) (?:notified|published))"
             r"(?: in the Gazette| under the Legislation Act 2019)?")


def commencement_info(root: ET.Element, today: dt.date) -> dict[str, Any] | None:
    """Return the instrument's own words on when it starts and whether they settle that all of it has started."""
    main = root.find("body")  # an amending Act's own clauses can be reprinted after the body
    schedule_provs = {id(prov) for sched in root.iter("schedule") for prov in sched.iter("prov")}
    body = [prov for prov in (root if main is None else main).iter("prov") if id(prov) not in schedule_provs]
    clauses, texts = [], []
    for index, prov in enumerate(body):
        content = prov.find("prov.body")
        text = comparable_text(content if content is not None else prov)
        named = "commencement" in (child_text(prov, "heading") or "").lower()
        starts = START_SENTENCE.findall(text)
        # Further on, "takes effect" is mostly about notices and orders, and "This section comes into force ..."
        # speaks only for itself; provision_status reads that.
        others = [found for found in starts if re.search(r"into (?:force|operation)$", found) and not re.search(r"\bThis (?:sub)?(?:section|clause|regulation|rule|part)\b", found, re.I)]
        if (named or starts) if index < 4 else others:
            clauses.append(prov)
            texts.append(text)
    if not clauses:
        return None
    raw_assent = nz_date_to_iso(root.attrib.get("date.assent")) or root.attrib.get("date.assent") or ""
    assent = dt.date.fromisoformat(raw_assent) if re.fullmatch(r"\d{4}-\d\d-\d\d", raw_assent) else None
    joined = " ".join(texts)
    tidy = re.sub(r"\s+([,.])", r"\1", joined).rstrip(". ")
    unknown_day = PUBLISHED if assent else f"(?:{PUBLISHED}|{ASSENT})"
    return {
        "label": child_text(clauses[0], "label"),
        "text": joined,
        "settled": commencement_settled(joined, assent, today) or bool(re.fullmatch(SINGLE_START + unknown_day, tidy, re.I)),
        "history_notes": [element_text(note) for prov in clauses for note in prov.findall(".//history-note")],
    }


def provision_status(
    prov: ET.Element,
    root: ET.Element,
    *,
    instrument: dict[str, Any],
    commencement: dict[str, Any] | None,
) -> tuple[str, str]:
    """Return (status, reason). Anything the source does not settle is not called in force."""
    deleted = deletion_status(prov, parent_map(root))
    if deleted:
        return ("repealed", f"the source marks this provision as {deleted}")
    legal = instrument.get("legal_status")
    if legal in {"repealed", "revoked", "not_in_force", "expired", "terminated", "lapsed"}:
        return ("not_in_force", f"the whole instrument is marked {legal.replace('_', ' ')}")
    if instrument.get("is_latest_version") is False:
        return ("historical_version", "this is an earlier version, not the current text")
    if legal != "in_force":
        return ("unknown", "the source's status for the whole instrument could not be read")
    if commencement and not commencement["settled"]:
        return (
            "commencement_unconfirmed",
            "the instrument is in force, but its commencement clause does not settle that every provision has started; "
            "read the commencement text before treating this provision as law in force",
        )
    bodies = [found for item in prov.iter("prov") if (found := item.find("prov.body")) is not None] or [prov]
    if any(START_SENTENCE.search(text) and text not in (commencement or {"text": ""})["text"] for text in map(comparable_text, bodies)):
        return (
            "commencement_unconfirmed",
            "the instrument is in force, but this provision has its own words on when something starts; read its text first",
        )
    return ("in_force", "the instrument is in force, its commencement leaves nothing to start later, and this provision is not marked as repealed")


def last_change(prov: ET.Element) -> dict[str, Any] | None:
    notes = prov.findall(".//history-note")
    if not notes:
        return None
    dated = []
    for note in notes:
        dated.append((nz_date_to_iso(child_text(note, "amendment-date")) or "", note))
    note = max(dated, key=lambda pair: pair[0])[1]
    return {
        "operation": child_text(note, "amending-operation"),
        "date": nz_date_to_iso(child_text(note, "amendment-date")),
        "affected": child_text(note, "amended-provision"),
        "note": element_text(note),
    }


def section_rows(root: ET.Element, *, limit: int | None = None) -> tuple[list[dict[str, Any]], int]:
    prov_to_schedule: dict[int, str] = {}
    for sched in root.iter("schedule"):
        sched_label = child_text(sched, "label")
        schedule_name = f"Schedule {sched_label}" if sched_label else "Schedule"
        for sched_prov in sched.iter("prov"):
            prov_to_schedule[id(sched_prov)] = schedule_name

    parents = parent_map(root)
    rows: list[dict[str, Any]] = []
    for prov in root.findall(".//prov"):
        raw_label = child_text(prov, "label")
        heading = child_text(prov, "heading")
        if not raw_label and not heading:
            continue
        schedule_name = prov_to_schedule.get(id(prov))
        if schedule_name is not None:
            label = f"{schedule_name} clause {raw_label}" if raw_label else None
            row: dict[str, Any] = {
                "label": label,
                "kind": "schedule-clause",
                "schedule": schedule_name,
                "heading": heading,
                "xml_id": prov.attrib.get("id"),
            }
        else:
            row = {
                "label": raw_label or None,
                "kind": "section",
                "heading": heading,
                "xml_id": prov.attrib.get("id"),
            }
        row["deletion_status"] = deletion_status(prov, parents)
        rows.append(row)
    total = len(rows)
    if limit is not None:
        rows = rows[:limit]
    return rows, total


SCHEDULE_QUERY_RE = re.compile(
    r"^(?:schedule|sched|sch)\.?\s*([0-9A-Za-z]+)"
    r"(?:\s*(?:clause|cl|c)\.?\s*([0-9A-Za-z()]+))?$",
    flags=re.I,
)


def _norm_label(value: str | None) -> str | None:
    if not value:
        return None
    return re.sub(r"\s+", "", value).lower()


def find_schedule(root: ET.Element, wanted: str) -> ET.Element | None:
    for sched in root.iter("schedule"):
        if _norm_label(child_text(sched, "label")) == wanted:
            return sched
    return None


def find_section(root: ET.Element, section: str) -> ET.Element | None:
    """Resolve a section, a schedule, or a clause within a schedule.

    Schedules live in a separate <schedule> tree, not under <prov>, so a bare
    ``.//prov`` walk silently misses them (e.g. Schedule 7 of the Companies
    Act 1993). Explicit "Schedule N" queries resolve against schedules only;
    bare labels prefer body sections, then fall back to schedules.
    """
    raw = section.strip()
    wanted = _norm_label(raw)
    if not wanted:
        return None

    sched_match = SCHEDULE_QUERY_RE.match(raw)
    if sched_match:
        sched = find_schedule(root, _norm_label(sched_match.group(1)))
        if sched is None:
            return None
        clause = _norm_label(sched_match.group(2))
        if not clause:
            return sched
        for prov in sched.iter("prov"):
            if _norm_label(child_text(prov, "label")) == clause:
                return prov
        return None

    # Body sections take precedence over identically-labelled schedule clauses.
    schedule_provs = {id(prov) for sched in root.iter("schedule") for prov in sched.iter("prov")}
    fallback = None
    for prov in root.findall(".//prov"):
        if _norm_label(child_text(prov, "label")) != wanted:
            continue
        if id(prov) not in schedule_provs:
            return prov
        fallback = fallback or prov
    return fallback or find_schedule(root, wanted)


def owning_schedule(root: ET.Element | None, prov: ET.Element) -> ET.Element | None:
    """Return the <schedule> containing ``prov``, if any."""
    if root is None or prov.tag == "schedule":
        return None
    for sched in root.iter("schedule"):
        for child in sched.iter("prov"):
            if child is prov:
                return sched
    return None


def section_payload(
    prov: ET.Element, act: dict[str, Any], root: ET.Element | None = None
) -> dict[str, Any]:
    label = child_text(prov, "label")
    heading = child_text(prov, "heading")
    schedule_label = None
    if prov.tag == "schedule":
        body = prov.find("schedule.provisions")
        kind = "schedule"
        schedule_label = f"Schedule {label}" if label else "Schedule"
        label = schedule_label
    else:
        body = prov.find("prov.body")
        sched = owning_schedule(root, prov)
        if sched is not None:
            # A clause inside a schedule is NOT a body section; labelling it
            # "section" is how duplicate labels end up misattributed.
            kind = "schedule-clause"
            sched_label = child_text(sched, "label")
            schedule_label = f"Schedule {sched_label}" if sched_label else "Schedule"
            label = f"{schedule_label} clause {label}" if label else None
        else:
            kind = "section"
    text = element_text(body if body is not None else prov)
    history = [element_text(note) for note in prov.findall(".//history-note")]
    xml_id = prov.attrib.get("id")
    source_url = act["source_url"] + (f"#{xml_id}" if xml_id else "")
    payload = {
        "label": label,
        "kind": kind,
        "heading": heading,
        "xml_id": xml_id,
        "text": text,
        "history_notes": history,
        "source_url": source_url,
    }
    payload["last_change"] = last_change(prov)
    payload["other_notes"] = [element_text(note) for note in prov.findall(".//amends-note")]
    if kind == "schedule-clause":
        payload["schedule"] = schedule_label
    return payload


def parse_total(html_text: str) -> int | None:
    match = re.search(r"has returned\s+([\d,]+|no)\s+results?", html_text, flags=re.I)
    if not match:
        return None
    return 0 if match.group(1).lower() == "no" else int(match.group(1).replace(",", ""))


TYPE_BADGES = {"act", "bill", "secondary_legislation", "amendment_paper"}


def card_badges(block: str) -> list[str]:
    """Status badges in a card, as snake_case. Read from the badge elements so a
    title such as "Current Account Act" or the text "Not in force" cannot leak in."""
    found = re.findall(r'<span[^>]*class="[^"]*\bbadge-component\b[^"]*"[^>]*>(.*?)</span>', block, flags=re.I | re.S)
    names = [re.sub(r"[^a-z0-9]+", "_", normalise_text(item).lower()).strip("_") for item in found]
    return list(dict.fromkeys(name for name in names if name and name not in TYPE_BADGES))


def legal_status(badges: list[str]) -> str | None:
    """The one badge that states legal effect, if any."""
    other = [badge for badge in badges if badge not in {"latest_version", "previous_version", "agency_published"}]
    return other[0] if len(other) == 1 else None


def href_to_item(href: str, title: str, block: str) -> dict[str, Any]:
    url = to_absolute(href)
    ref = ref_from_url(url)
    kind = ref["type"] if ref else None
    as_at_match = re.search(r"as at\s+([0-9]{1,2}\s+[A-Za-z]+\s+[0-9]{4}(?:\s+\([^)]*\))?)", block)
    as_at = nz_date_to_iso(as_at_match.group(1)) if as_at_match else None
    status = card_badges(block)
    admin = re.search(r"Administered by\s+([^<]+)", block)
    return {
        "title": normalise_text(title),
        "url": url,
        "work_id": work_id(ref) if ref else None,
        "type": kind,
        "subtype": ref["subtype"] if ref else None,
        "year": ref["year"] if ref else None,
        "number": ref["number"] if ref else None,
        "as_at": as_at,
        "status": status,
        "legal_status": legal_status(status),
        "agency_published": "agency_published" in status or bool(ref and ref["subtype"] == AGENCY_SUBTYPE),
        "administered_by": normalise_text(admin.group(1)) if admin else None,
    }


def parse_search_cards(html_text: str, *, limit: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    anchor_re = re.compile(
        r'<a[^>]+class="[^"]*\blink-visited-style\b[^"]*"[^>]+href="([^"]+)"[^>]*>\s*'
        r'<h3[^>]*class="[^"]*\blegislation-card__title\b[^"]*"[^>]*>(.*?)</h3>',
        flags=re.I | re.S,
    )
    for match in anchor_re.finditer(html_text):
        href = html.unescape(match.group(1))
        if not href.startswith(("/act/", "/bill/", "/secondary-legislation/", "https://www.legislation.govt.nz/")):
            continue
        title = match.group(2)
        card_start = html_text.rfind('<div class="legislation-card card', 0, match.start())
        next_card = html_text.find('<div class="legislation-card card', match.end())
        card_end = next_card if next_card != -1 else min(len(html_text), match.end() + 2500)
        block = html_text[card_start:card_end] if card_start != -1 else html_text[match.start() : card_end]
        item = href_to_item(href, title, block)
        if item["url"] in seen:
            continue
        seen.add(item["url"])
        results.append(item)
        if len(results) >= limit:
            break
    return results


def web_search(
    *,
    query: str | None,
    legislation_type: str | None,
    search_field: str,
    bill_status: str | None,
    sort_by: str | None,
    limit: int,
    timeout: int,
) -> dict[str, Any]:
    params: dict[str, str] = {
        "per_page": str(clamp_limit(limit)),
        "search_field": search_field,
    }
    if query:
        params["search_term"] = query
    if legislation_type:
        # The site ignores "secondary-legislation" and answers "no results"; its
        # filter value uses an underscore even though its URLs use a hyphen.
        params["legislation_type"] = API_TYPE[legislation_type]
        if legislation_type == "bill":
            params["search_for"] = "bill"
    if bill_status:
        params["bill_status"] = bill_status
    if sort_by:
        params["sort_by"] = sort_by

    url = BASE_URL + "/items/?" + urllib.parse.urlencode(params)
    html_text, final_url = fetch_text(url, timeout=timeout)
    total = parse_total(html_text)
    results = parse_search_cards(html_text, limit=limit)
    if total is None:
        raise CliError(
            "the search page did not state a result count; its layout may have changed",
            code="upstream_parse_error",
            source_url=final_url,
        )
    if total and not results:
        raise CliError(
            f"the site reports {total} results but none could be read; its layout may have changed",
            code="upstream_parse_error",
            source_url=final_url,
        )
    return {
        "source": "legislation.govt.nz web search",
        "source_url": final_url,
        "total": total,
        "returned": len(results),
        "complete": len(results) >= total,
        "results": results,
    }


def api_key() -> str | None:
    return os.environ.get("LEGISLATION_NZ_API_KEY") or os.environ.get("PCO_API_KEY")


def api_search(
    *,
    query: str | None,
    legislation_type: str | None,
    search_field: str,
    sort_by: str | None,
    limit: int,
    timeout: int,
) -> dict[str, Any]:
    key = api_key()
    if not key:
        raise CliError(
            "PCO developer API key is required; request one from contact@pco.govt.nz and set LEGISLATION_NZ_API_KEY",
            code="api_key_required",
            source_url=f"{API_BASE_URL}/v0/works/",
        )
    params: dict[str, str] = {
        "per_page": str(clamp_limit(limit)),
        "search_field": search_field,
    }
    if query:
        params["search_term"] = query
    if legislation_type:
        params["legislation_type"] = API_TYPE[legislation_type]
    if sort_by:
        params["sort_by"] = sort_by
    url = f"{API_BASE_URL}/v0/works/?" + urllib.parse.urlencode(params)
    data, final_url = fetch_json(url, timeout=timeout, extra_headers={"X-Api-Key": key})
    rows = []
    for item in data.get("results", [])[:limit]:
        latest = item.get("latest_matching_version") or {}
        formats = latest.get("formats") or []
        rows.append(
            {
                "title": latest.get("title"),
                "url": next((f.get("url") for f in formats if f.get("type") == "html"), None),
                "work_id": item.get("work_id"),
                "version_id": latest.get("version_id"),
                "type": item.get("legislation_type"),
                "status": item.get("legislation_status"),
                "is_latest_version": latest.get("is_latest_version"),
                "formats": formats,
            }
        )
    return {
        "source": "api.legislation.govt.nz v0 works",
        "source_url": final_url,
        "total": data.get("total"),
        "results": rows,
    }


def parse_version_cards(html_text: str, *, limit: int) -> list[dict[str, Any]]:
    versions: list[dict[str, Any]] = []
    starts = [m.start() for m in re.finditer(r'<div class="card mb-3 version-card[^"]*" id="version-[^"]+">', html_text)]
    for index, start in enumerate(starts[:limit]):
        end = starts[index + 1] if index + 1 < len(starts) else min(len(html_text), start + 7000)
        block = html_text[start:end]
        id_match = re.search(r'id="version-([^"]+)"', block)
        anchor = re.search(
            r'<a[^>]+class="[^"]*\blink-visited-style\b[^"]*"[^>]+href="([^"]+)"[^>]*>\s*'
            r'<h3[^>]*class="[^"]*\blegislation-card__title\b[^"]*"[^>]*>(.*?)</h3>',
            block,
            flags=re.I | re.S,
        )
        date_value = id_match.group(1) if id_match else None
        status = "latest" if "Latest version" in normalise_text(block) else "previous"
        amendments = []
        for amendment in re.findall(
            r'<div[^>]+class="[^"]*\bincorporated-amendments?\b[^"]*"[^>]*>(.*?)</div>',
            block,
            flags=re.I | re.S,
        ):
            text = normalise_text(amendment)
            if text:
                amendments.append(text)
        versions.append(
            {
                "as_at": date_value,
                "title": re.sub(r"\s*\(Viewing now\)$", "", normalise_text(anchor.group(2))) if anchor else None,
                "url": to_absolute(anchor.group(1)) if anchor else None,
                "status": status,
                "legal_status": legal_status(card_badges(block)),
                "pdf_url": to_absolute(re.search(r'href="([^"]+\.pdf)"', block).group(1))
                if re.search(r'href="([^"]+\.pdf)"', block)
                else None,
                "incorporated_amendments": amendments,
            }
        )
    return versions


def fetch_versions(ref: dict[str, str], *, timeout: int) -> tuple[list[dict[str, Any]], bool, str]:
    """Return (versions newest first, whether older ones exist on a further page, url).

    The plain URL lists the newest 50. Its paging needs a query string, which the
    site's robots.txt disallows, so older versions are reported as not read.
    """
    url = canonical_url(ref, version="latest").rstrip("/") + "/versions/"
    html_text, final_url = fetch_text(url, timeout=timeout)
    versions = parse_version_cards(html_text, limit=1000)
    if not versions:
        raise CliError("no versions could be read from the versions page", code="upstream_parse_error", source_url=final_url)
    more = bool(re.search(r'<a[^>]+rel="next"', html_text))
    return versions, more, final_url


def instrument_status(ref: dict[str, str], as_at: str | None, *, timeout: int) -> dict[str, Any]:
    """Status of the whole instrument, as the site labels it. Never guesses."""
    try:
        versions, _, url = fetch_versions(ref, timeout=timeout)
    except CliError as exc:
        return {"legal_status": None, "is_latest_version": None, "status_source_url": exc.source_url, "warning": f"status not read: {exc}"}
    latest = next((item for item in versions if item["status"] == "latest"), None)
    wanted = ref.get("version", "latest")
    if wanted == "latest":
        card = latest
    else:
        card = next((item for item in versions if item["as_at"] in {wanted, as_at}), None)
    return {
        "legal_status": card["legal_status"] if card else None,
        "is_latest_version": card["status"] == "latest" if card else None,
        "latest_version": latest["as_at"] if latest else None,
        "status_source_url": url,
    }


def rss_feed(params: dict[str, str], *, timeout: int) -> tuple[str, bytes | None]:
    url = BASE_URL + "/api_keys/?" + urllib.parse.urlencode(params)
    body, final_url, content_type = fetch_bytes(
        url,
        timeout=timeout,
        accept="application/json,application/atom+xml,application/xml,text/xml,*/*;q=0.8",
        method="POST",
    )
    if "xml" in content_type or body.lstrip().startswith(b"<?xml"):
        return final_url, body
    try:
        data = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise CliError("official RSS generator returned neither JSON nor XML", code="upstream_parse_error", source_url=final_url) from exc
    feed_url = data.get("url")
    if not feed_url:
        raise CliError("official RSS generator did not return a feed URL", code="upstream_parse_error", source_url=url)
    return feed_url, None


def parse_atom_feed(xml_text: bytes) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise CliError("could not parse official RSS/Atom feed", code="upstream_parse_error") from exc
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", ns):
        link = entry.find("atom:link", ns)
        url = link.attrib.get("href") if link is not None else entry.findtext("atom:id", default="", namespaces=ns)
        published = entry.findtext("atom:published", default=None, namespaces=ns)
        updated = entry.findtext("atom:updated", default=None, namespaces=ns)
        content = entry.findtext("atom:content", default="", namespaces=ns)
        ref = ref_from_url(url or "")
        entries.append(
            {
                "title": normalise_text(entry.findtext("atom:title", default="", namespaces=ns)),
                "url": url,
                "work_id": work_id(ref) if ref else None,
                "type": ref["type"] if ref else None,
                "published": published,
                "updated": updated,
                "summary": normalise_text(content),
            }
        )
    return entries


def output(data: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return

    command = data.get("command")
    if command == "get-act":
        act = data["act"]
        number = f" ({act['year']} No {act['number']})" if act.get("number") else ""
        print(f"{act.get('title')}{number}")
        if act.get("agency_published"):
            print(f"listed as: {act.get('listed_status') or 'unknown'} | {act.get('administered_by') or '-'} | source: {act.get('source_url')}")
            for link in act["agency_links"]:
                print(f"- {link['label']}: {link['url']}")
            print(act["note"])
            return
        print(f"as at: {act.get('as_at') or '-'} | status: {act['instrument_status'].get('legal_status') or 'unknown'} | source: {act.get('source_url')}")
        if act.get("type_note"):
            print(f"note: {act['type_note']}")
        print(f"sections shown: {len(data.get('sections', []))} of {data.get('sections_total', 0)}")
        for row in data.get("sections", [])[:20]:
            label = row.get("label") or "-"
            heading = row.get("heading") or ""
            ended = f" [{row['deletion_status']}]" if row.get("deletion_status") else ""
            print(f"- {label}: {heading}{ended}")
    elif command == "get-section":
        act = data["act"]
        section = data["section"]
        print(f"{act.get('title')} section {section.get('label')}: {section.get('heading')}")
        print(f"status: {section['provision_status']} ({section['provision_status_reason']}) | as at: {section.get('as_at') or '-'}")
        if act.get("type_note"):
            print(f"note: {act['type_note']}")
        print(section.get("text") or "(the source holds no text for this provision)")
        if section["provision_status"] == "commencement_unconfirmed":
            print(f"commencement: {(act['commencement'] or {}).get('text') or 'see the text above'}")
        for note in section["history_notes"] + section["other_notes"]:
            print(f"history: {note}")
        print(f"source: {section.get('source_url')}")
    elif command in {"search", "list-bills", "updates"}:
        shown = len(data.get("results", []))
        total = data.get("total")
        print(f"{command}: {shown if total is None else total} result(s)" + (f", showing {shown}" if total and total > shown else ""))
        for item in data.get("results", [])[: data.get("limit", DEFAULT_LIMIT)]:
            date = item.get("as_at") or item.get("published") or item.get("updated") or "-"
            status = item.get("legal_status") or ", ".join(item.get("status") or []) or "status not stated"
            print(f"- {item.get('title')} [{date}] {status}" if command != "updates" else f"- {item.get('title')} [{date}]")
            if item.get("agency_published"):
                print("  agency-published: text is on the agency's site")
            if item.get("url"):
                print(f"  {item['url']}")
    elif command == "versions":
        act = data["act"]
        print(f"{act.get('title')}: {len(data.get('versions', []))} version(s)")
        for item in data.get("versions", []):
            print(f"- {item.get('as_at')}: {item.get('status')} {item.get('legal_status') or 'status unknown'} {item.get('url') or ''}")
        if not data["complete"]:
            print("(older versions exist that are not listed here)")
    elif command == "changes":
        print(f"{data['act'].get('title')}: {data['total']} change(s) from version {data['from_version']} to {data['to_version']}")
        for item in data["changes"]:
            note = (item.get("last_change") or {}).get("note")
            print(f"- {item['change']}: {item['label'] or '-'} {item['heading'] or ''}" + (f" | {note}" if note else ""))
            if "after_text" in item:
                print(f"  before: {item['before_text']}\n  after: {item['after_text']}")
        for warning in data["warnings"]:
            print(f"note: {warning}")
        print(f"source: {data['source_url']}")
    elif command == "sources":
        print("legislation-nz official sources:")
        for item in data["sources"]:
            print(f"- {item['name']}: {item['url']}")
            print(f"  {item['note']}")
    else:
        print(json.dumps(data, indent=2, ensure_ascii=False))


def output_error(exc: CliError, args: argparse.Namespace) -> None:
    if getattr(args, "json", False):
        print(
            json.dumps(
                {
                    "command": getattr(args, "command", None),
                    "status": "error",
                    "error": exc.code,
                    "message": str(exc),
                    "source_url": exc.source_url,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return

    detail = f"legislation-nz: {exc.code}: {exc}"
    if exc.source_url:
        detail += f" (source: {exc.source_url})"
    print(detail, file=sys.stderr)


def parse_agency_page(html_text: str, ref: dict[str, str], url: str) -> dict[str, Any]:
    """Read the listing page of a rule that an agency, not the PCO, publishes."""
    title = re.search(r"<h1\b[^>]*>(.*?)</h1>", html_text, flags=re.I | re.S)
    badges = card_badges(html_text)
    if not title or "agency_published" not in badges:
        raise CliError("could not read the agency-published listing page", code="upstream_parse_error", source_url=url)

    def field(label: str) -> str | None:
        match = re.search(rf">\s*{label}\s*</div>\s*<div[^>]*>(.*?)</div>", html_text, flags=re.I | re.S)
        value = normalise_text(match.group(1)) if match else ""
        return value if value not in {"", "-"} else None

    links = []
    for href, label in re.findall(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", html_text, flags=re.I | re.S):
        text = normalise_text(label)
        if re.match(r"Download|Find this legislation on agency website", text, flags=re.I) and href.startswith("http"):
            links.append({"label": text, "url": html.unescape(href)})
    made_under = re.search(r"<p>(This secondary legislation is made under.*?)</p>", html_text, flags=re.I | re.S)
    admin = re.search(r"Administered by\s+([^<]+)", html_text)
    published = re.search(r"as at\s+(\d{1,2} [A-Za-z]+ \d{4})", html_text)
    return {
        "title": normalise_text(title.group(1)),
        "work_id": work_id(ref),
        "type": ref["type"],
        "subtype": ref["subtype"],
        "as_at": nz_date_to_iso(published.group(1)) if published else None,
        "agency_published": True,
        "listed_status": legal_status([badge for badge in badges if badge != "unmatched"]),
        "unmatched": "unmatched" in badges,
        "administered_by": normalise_text(admin.group(1)) if admin else None,
        "made_under": normalise_text(made_under.group(1)) if made_under else None,
        "commencement_date": field("Commencement date"),
        "end_date": field("End date"),
        "agency_links": list({link["url"]: link for link in links}.values()),
        "source_url": url,
        "text_available": False,
        "note": AGENCY_NOTE,
    }


def cmd_get_act(args: argparse.Namespace) -> None:
    ref = resolve_ref(args.act_id, args.type)
    if ref["subtype"] == AGENCY_SUBTYPE:
        if args.version:
            ref["version"] = args.version
        html_text, final_url = fetch_text(canonical_url(ref), timeout=args.timeout)
        output(
            {
                "command": "get-act",
                "status": "ok",
                "retrieved_at": now_iso(),
                "source": "legislation.govt.nz agency-published listing",
                "act": parse_agency_page(html_text, ref, final_url),
                "sections_total": None,
                "sections": [],
            },
            args.json,
        )
        return
    root, ref, xml_url = load_xml(args.act_id, version=args.version, timeout=args.timeout, legislation_type=args.type)
    act = act_metadata(root, ref, xml_url)
    act["instrument_status"] = instrument_status(ref, act["as_at"], timeout=args.timeout)
    act["commencement"] = commencement_info(root, nz_today())
    section_limit = None if args.all_sections else args.sections_limit
    sections, total = section_rows(root, limit=section_limit)
    output(
        {
            "command": "get-act",
            "status": "ok",
            "retrieved_at": now_iso(),
            "source": "legislation.govt.nz XML format",
            "act": act,
            "sections_total": total,
            "sections_truncated": section_limit is not None and total > len(sections),
            "sections": sections,
        },
        args.json,
    )


def cmd_get_section(args: argparse.Namespace) -> None:
    root, ref, xml_url = load_xml(args.act_id, version=args.version, timeout=args.timeout, legislation_type=args.type)
    act = act_metadata(root, ref, xml_url)
    prov = find_section(root, args.section)
    if prov is None:
        raise CliError(f"section {args.section} not found in {act.get('title') or args.act_id}", code="not_found", source_url=act["source_url"])
    act["instrument_status"] = instrument_status(ref, act["as_at"], timeout=args.timeout)
    act["commencement"] = commencement_info(root, nz_today())
    section = section_payload(prov, act, root)
    section["as_at"] = act["as_at"]
    section["provision_status"], section["provision_status_reason"] = provision_status(
        prov, root, instrument=act["instrument_status"], commencement=act["commencement"]
    )
    output(
        {
            "command": "get-section",
            "status": "ok",
            "retrieved_at": now_iso(),
            "source": "legislation.govt.nz XML format",
            "act": act,
            "section": section,
        },
        args.json,
    )


def comparable_text(element: ET.Element, *, skip: tuple[str, ...] = ("notes", "history")) -> str:
    """Text without history notes, so an added note alone is not a change."""
    parts: list[str] = []

    def walk(node: ET.Element) -> None:
        parts.append(node.text or "")
        for child in node:
            if child.tag not in skip:
                walk(child)
            parts.append(child.tail or "")

    walk(element)
    return normalise_text(" ".join(parts))


def comparison_units(root: ET.Element) -> dict[str, dict[str, Any]]:
    """Every clause, plus the parts of each schedule that sit outside clauses
    (tables, forms, lists), keyed by the source's stable element id."""
    parents = parent_map(root)
    schedule_of = {id(prov): sched for sched in root.iter("schedule") for prov in sched.iter("prov")}
    units: dict[str, dict[str, Any]] = {}
    for element in root.iter():
        if element.tag not in {"prov", "schedule"}:
            continue
        label = child_text(element, "label")
        if element.tag == "schedule":
            name, text = f"Schedule {label}" if label else "Schedule", comparable_text(element, skip=("notes", "history", "prov"))
        else:
            sched = schedule_of.get(id(element))
            sched_label = child_text(sched, "label") if sched is not None else None
            name = f"Schedule {sched_label or ''}".strip() + f" clause {label}" if sched is not None else label
            text = comparable_text(element)
        key = element.attrib.get("id") or f"{element.tag}:{name}"
        if key in units:
            raise CliError(f"two provisions share the id {key}, so versions cannot be compared", code="upstream_parse_error")
        units[key] = {
            "label": name,
            "kind": "schedule" if element.tag == "schedule" else "clause",
            "heading": child_text(element, "heading"),
            "deletion": deletion_status(element, parents),
            "text": text,
            "last_change": last_change(element) if element.tag == "prov" else None,
        }
    return units


def compare_versions(old: ET.Element, new: ET.Element, *, with_text: bool = False) -> list[dict[str, Any]]:
    before, after = comparison_units(old), comparison_units(new)
    changes: list[dict[str, Any]] = []

    def squash(text: str) -> str:
        return re.sub(r"\s+", "", text)

    for key in [*after, *(key for key in before if key not in after)]:
        a, b = before.get(key), after.get(key)
        if a is None:
            kind = "added"
        elif b is None:
            kind = "removed"
        elif b["deletion"] and not a["deletion"]:
            kind = "repealed"
        elif a["deletion"] and not b["deletion"]:
            kind = "restored"
        elif squash(a["text"]) != squash(b["text"]):
            kind = "text_changed"
        else:
            continue
        unit = b or a
        assert unit is not None
        row = {"change": kind, "label": unit["label"], "kind": unit["kind"], "heading": unit["heading"], "xml_id": key,
               "last_change": b["last_change"] if b else None}
        if with_text:
            row["before_text"] = a["text"] if a else None
            row["after_text"] = b["text"] if b else None
        changes.append(row)
    return changes


def iso_date(value: str | None, option: str) -> str | None:
    if value is None:
        return None
    try:
        return dt.date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise CliError(f"{option} must be a date such as 2026-07-01", code="bad_input") from exc


def version_day(version: dict[str, Any]) -> str:
    # Ids can carry a suffix when two versions share a day, e.g. 2026-09-30B.
    return str(version["as_at"] or "")[:10]


def cmd_changes(args: argparse.Namespace) -> None:
    since, until = iso_date(args.since, "--since"), iso_date(args.to, "--to")
    assert since is not None
    today = nz_today().isoformat()
    if since > today or (until and until < since):
        raise CliError("--since must not be in the future or after --to", code="bad_input")
    root, ref, xml_url = load_xml(args.act_id, version=None, timeout=args.timeout, legislation_type=args.type)
    act = act_metadata(root, ref, xml_url)
    versions, more, versions_url = fetch_versions({**ref, "version": "latest"}, timeout=args.timeout)
    end = until or today
    older = [item for item in versions if version_day(item) <= since]
    current = [item for item in versions if version_day(item) <= end]
    if not older and more:
        raise CliError(
            f"the version in force on {since} is older than the newest {len(versions)} versions this skill can list; use a later --since",
            code="history_not_covered",
            source_url=versions_url,
        )
    if not current:
        raise CliError(f"no version existed on {end}; the first is {version_day(versions[-1])}", code="not_found", source_url=versions_url)
    first_after_since = not older
    base, target = (older[0] if older else versions[-1]), current[0]
    changes: list[dict[str, Any]] = []
    if base["as_at"] != target["as_at"]:
        old_root, _, _ = fetch_version_xml(ref, base, timeout=args.timeout)
        new_root = root if target["status"] == "latest" else fetch_version_xml(ref, target, timeout=args.timeout)[0]
        changes = compare_versions(old_root, new_root, with_text=args.text)
    between = versions[versions.index(target) : versions.index(base)]
    warnings = ["Version dates are when changes took effect in the text; a change made but not yet in effect is not shown."]
    if first_after_since:
        warnings.append(f"The instrument has no version as early as {since}; it is compared from its first version, {base['as_at']}.")
    if target["legal_status"] != "in_force":
        ended = f" (ended {act['terminated']})" if act["terminated"] else ""
        warnings.insert(0, f"The whole instrument is marked {target['legal_status'] or 'with a status that could not be read'}{ended}. Its clauses are not marked one by one.")
    output(
        {
            "command": "changes",
            "status": "ok",
            "retrieved_at": now_iso(),
            "source": "legislation.govt.nz dated XML versions",
            "source_url": versions_url,
            "act": act,
            "since": since,
            "to": end,
            "from_version": base["as_at"],
            "to_version": target["as_at"],
            "from_status": base["legal_status"],
            "to_status": target["legal_status"],
            "new_since": first_after_since,
            "versions_between": [
                {key: item[key] for key in ("as_at", "legal_status", "incorporated_amendments", "url")} for item in between
            ],
            "total": len(changes),
            "changes": changes,
            "warnings": warnings,
        },
        args.json,
    )


def fetch_version_xml(
    ref: dict[str, str], version: dict[str, Any], *, timeout: int
) -> tuple[ET.Element, dict[str, str], str]:
    name = "latest" if version["status"] == "latest" else str(version["as_at"])
    return fetch_xml({**ref, "version": name}, timeout=timeout)


def cmd_search(args: argparse.Namespace) -> None:
    legislation_type = type_from_user(args.type)
    source = args.source
    if source == "auto":
        source = "api" if api_key() else "web"
    if source == "api":
        data = api_search(
            query=args.query,
            legislation_type=legislation_type,
            search_field=args.field,
            sort_by=args.sort,
            limit=args.limit,
            timeout=args.timeout,
        )
    else:
        data = web_search(
            query=args.query,
            legislation_type=legislation_type,
            search_field=args.field,
            bill_status=None,
            sort_by=args.sort,
            limit=args.limit,
            timeout=args.timeout,
        )
    output(
        {
            "command": "search",
            "status": "ok",
            "retrieved_at": now_iso(),
            "query": args.query,
            "type": legislation_type,
            "field": args.field,
            "limit": args.limit,
            **data,
        },
        args.json,
    )


def cmd_versions(args: argparse.Namespace) -> None:
    ref = resolve_ref(args.act_id, args.type)
    if args.version:
        ref["version"] = args.version
    if ref["subtype"] == AGENCY_SUBTYPE:
        act: dict[str, Any] = {"title": None, "work_id": work_id(ref), "agency_published": True, "note": AGENCY_NOTE}
    else:
        root, ref, xml_url = load_xml(args.act_id, version=args.version, timeout=args.timeout, legislation_type=args.type)
        act = act_metadata(root, ref, xml_url)
    versions, more, final_url = fetch_versions(ref, timeout=args.timeout)
    act["title"] = act["title"] or versions[0]["title"]
    shown = versions[: max(args.limit, 1)]
    output(
        {
            "command": "versions",
            "status": "ok",
            "retrieved_at": now_iso(),
            "source": "legislation.govt.nz versions page",
            "source_url": final_url,
            "act": act,
            "limit": args.limit,
            "complete": not more and len(shown) == len(versions),
            "versions": shown,
        },
        args.json,
    )


def cmd_updates(args: argparse.Namespace) -> None:
    since_dt = parse_iso_or_none(args.since)
    if since_dt is None:
        raise CliError("--since must be an ISO date or datetime, for example 2026-07-01", code="bad_input")
    if since_dt.tzinfo is None:
        since_dt = since_dt.replace(tzinfo=dt.timezone.utc)

    params = {"id": "search"}
    legislation_type = type_from_user(args.type)
    if legislation_type:
        params["legislation_type"] = API_TYPE[legislation_type]
    feed_url, body = rss_feed(params, timeout=args.timeout)
    final_url = feed_url
    if body is None:
        body, final_url, _ = fetch_bytes(feed_url, timeout=args.timeout, accept="application/atom+xml,application/xml,text/xml,*/*;q=0.8")
    entries = parse_atom_feed(body)
    filtered = []
    for entry in entries:
        updated = parse_iso_or_none(entry.get("updated")) or parse_iso_or_none(entry.get("published"))
        if updated and updated >= since_dt:
            filtered.append(entry)
    shown = filtered[: max(args.limit, 0)]
    dates = [parse_iso_or_none(entry.get("updated")) or parse_iso_or_none(entry.get("published")) for entry in entries]
    oldest = min((date for date in dates if date), default=None)
    output(
        {
            "command": "updates",
            "status": "ok",
            "retrieved_at": now_iso(),
            "source": "legislation.govt.nz generated Atom feed",
            "source_url": final_url,
            "since": args.since,
            "type": legislation_type,
            "limit": args.limit,
            "total": len(filtered),
            "feed_oldest_entry": oldest.isoformat() if oldest else None,
            "complete": bool(oldest and oldest <= since_dt and len(shown) == len(filtered)),
            "results": shown,
        },
        args.json,
    )


def cmd_list_bills(args: argparse.Namespace) -> None:
    data = web_search(
        query=args.query,
        legislation_type="bill",
        search_field="title",
        bill_status="current" if args.current else None,
        sort_by=args.sort,
        limit=args.limit,
        timeout=args.timeout,
    )
    output(
        {
            "command": "list-bills",
            "status": "ok",
            "retrieved_at": now_iso(),
            "current_only": args.current,
            "query": args.query,
            "limit": args.limit,
            **data,
        },
        args.json,
    )


def cmd_sources(args: argparse.Namespace) -> None:
    output(
        {
            "command": "sources",
            "status": "ok",
            "retrieved_at": now_iso(),
            "sources": [
                {
                    "name": "New Zealand Legislation website",
                    "url": BASE_URL,
                    "note": "Official home for New Zealand Acts, Bills, and secondary legislation; keyless HTML and XML format URLs are used by this skill.",
                },
                {
                    "name": "PCO developer API",
                    "url": f"{API_BASE_URL}/docs/",
                    "note": "Supported API with /v0/works, /v0/works/{work_id}/versions, and /v0/versions/{version_id}; requires a free API key requested from contact@pco.govt.nz.",
                },
                {
                    "name": "Official web feeds",
                    "url": f"{BASE_URL}/learn-more/find-and-use-legislation/keep-up-to-date-with-legislation/",
                    "note": "Official generated Atom feeds for updates; this skill requests a feed URL through the public website endpoint.",
                },
                {
                    "name": "Bulk XML dataset catalogue",
                    "url": "https://catalogue.data.govt.nz/dataset/new-zealand-legislation",
                    "note": "Catalogue entry for the whole-corpus XML directory and related resources; availability may be affected by bot protection.",
                },
            ],
        },
        args.json,
    )


def add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="network timeout in seconds (default: 10)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Query official New Zealand legislation sources")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("get-act", help="fetch metadata and headings for an Act or regulation")
    p.add_argument("act_id", help="year/number such as 2003/52, 'regulation 2020/174', work_id, version_id, or legislation.govt.nz URL")
    p.add_argument("--version", default=None, help="version date YYYY-MM-DD, or latest")
    p.add_argument("--type", choices=REF_TYPES, default=None, help="type of a bare year/number (default: Act, then regulation)")
    p.add_argument("--sections-limit", type=int, default=200, help="maximum section headings to include")
    p.add_argument("--all-sections", action="store_true", help="include all section headings")
    add_common(p)
    p.set_defaults(func=cmd_get_act)

    p = sub.add_parser("get-section", help="fetch one section, regulation or clause with its status")
    p.add_argument("act_id", help="year/number such as 2003/52, 'regulation 2020/174', work_id, version_id, or legislation.govt.nz URL")
    p.add_argument("section", help="section label, for example 5 or 83ZE")
    p.add_argument("--version", default=None, help="version date YYYY-MM-DD, or latest")
    p.add_argument("--type", choices=REF_TYPES, default=None, help="type of a bare year/number (default: Act, then regulation)")
    add_common(p)
    p.set_defaults(func=cmd_get_section)

    p = sub.add_parser("search", help="search official legislation records")
    p.add_argument("query", help="search keywords")
    p.add_argument("--type", choices=["act", "bill", "regulation", "secondary-legislation"], default=None)
    p.add_argument("--field", choices=["title", "content"], default="title")
    p.add_argument("--sort", choices=["relevance", "title_asc", "title_desc", "year_asc", "year_desc", "most_recently_updated"], default=None)
    p.add_argument("--source", choices=["auto", "web", "api"], default="auto", help="auto uses API when LEGISLATION_NZ_API_KEY is set, otherwise web")
    p.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    add_common(p)
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("versions", help="list point-in-time versions for a work")
    p.add_argument("act_id", help="year/number such as 2003/52, 'regulation 2020/174', work_id, version_id, or legislation.govt.nz URL")
    p.add_argument("--version", default=None, help="starting version date, or latest")
    p.add_argument("--limit", type=int, default=25)
    p.add_argument("--type", choices=REF_TYPES, default=None, help="type of a bare year/number (default: Act, then regulation)")
    add_common(p)
    p.set_defaults(func=cmd_versions)

    p = sub.add_parser("changes", help="list clauses of one Act or regulation that changed since a date")
    p.add_argument("act_id", help="year/number, work_id, or legislation.govt.nz URL")
    p.add_argument("--since", required=True, help="date YYYY-MM-DD")
    p.add_argument("--to", default=None, help="end date YYYY-MM-DD (default: today)")
    p.add_argument("--type", choices=REF_TYPES, default=None, help="type of a bare year/number (default: Act, then regulation)")
    p.add_argument("--text", action="store_true", help="include the full text before and after each change")
    add_common(p)
    p.set_defaults(func=cmd_changes)

    p = sub.add_parser("updates", help="list official feed updates since a date")
    p.add_argument("--since", required=True, help="ISO date/datetime, for example 2026-07-01")
    p.add_argument("--type", choices=["act", "bill", "regulation", "secondary-legislation"], default=None)
    p.add_argument("--limit", type=int, default=20)
    add_common(p)
    p.set_defaults(func=cmd_updates)

    p = sub.add_parser("list-bills", help="list Bills currently before Parliament")
    p.add_argument("query", nargs="?", default=None, help="optional title search")
    p.add_argument("--all-statuses", dest="current", action="store_false", help="include enacted and terminated Bills too")
    p.add_argument("--sort", choices=["relevance", "title_asc", "title_desc", "year_asc", "year_desc", "most_recently_updated"], default="most_recently_updated")
    p.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    add_common(p)
    p.set_defaults(func=cmd_list_bills, current=True)

    p = sub.add_parser("sources", aliases=["datasets"], help="describe official data sources and caveats")
    add_common(p)
    p.set_defaults(func=cmd_sources)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except CliError as exc:
        output_error(exc, args)
        raise SystemExit(1)
    except KeyboardInterrupt:
        print("legislation-nz: interrupted", file=sys.stderr)
        raise SystemExit(130)


if __name__ == "__main__":
    main()
