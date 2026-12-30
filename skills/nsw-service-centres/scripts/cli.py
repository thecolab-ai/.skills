#!/usr/bin/env python3
"""Read a named Service NSW location's address, notices and dated hours."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.service.nsw.gov.au"
BASE = "https://" + HOST
SEARCH = BASE + "/jsonapi/node/store"
OWNER = "Service NSW"
LICENCE = "© State of New South Wales (Service NSW) 2025. CC BY 4.0 with exceptions. Selected and reformatted."
SCOPE = ("Posted hours in local centre time. Times can change at short notice. "
         "Service availability, appointments and current queues unknown.")
WITHDRAWN = re.compile(r"<(?:s|strike|del)\b|<[^>]*(?:line-through|\shidden\b|display\s*:\s*none"
                       r"|visibility\s*:\s*(?:hidden|collapse))", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def search_url(term):
    return SEARCH + "?" + urlencode({
        "filter[status][value]": 1, "filter[title][condition][path]": "title",
        "filter[title][condition][operator]": "CONTAINS", "filter[title][condition][value]": term,
        "sort": "title", "fields[node--store]": "title,path,field_store_status_text",
        "page[limit]": 50, "page[offset]": 0,
    })


def check_url(requested, final):
    # Compare decoded pairs, retaining duplicate and blank parameters.
    expected, actual = urlsplit(requested), urlsplit(final)
    query = sorted(parse_qsl(expected.query, keep_blank_values=True))
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path != expected.path or actual.fragment
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) != query):
        raise ValueError("Source changed the requested path or search parameters")


def search_name(text):
    # Match the directory's spelling before its CONTAINS filter runs.
    text = re.sub("[\"'\u0060\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(text))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).split())


def fold_name(text):
    return search_name(text).casefold()


def location(data, term, meta):
    check_url(search_url(term), data["links"]["self"]["href"])
    total = data["meta"]["count"]
    rows = data["data"]
    if (type(total) is not int or total < 0 or not isinstance(rows, list) or "errors" in data
            or "prev" in data["links"] or len(rows) != min(50, total)
            or ("next" in data["links"]) != (total > 50)):
        raise ValueError("Incomplete location search")
    if not total and (set(data["links"]) != {"self"} or set(data["meta"]) != {"count"}
                      or set(data) - {"jsonapi", "links", "meta", "data"}):
        raise ValueError("Unexpected empty location response")
    meta.update(total_matches=total, paging_complete=total <= 50)
    if not total:
        raise InputError("No matching Service NSW location name")
    sites, skipped = {}, []
    unknown_title = False
    for pos, item in enumerate(rows, 1):
        name = None
        try:
            attrs = item["attributes"]
            name = attrs["title"].strip()
            alias = attrs["path"]["alias"]
            note = attrs["field_store_status_text"]
            if (not name or not re.fullmatch(r"/service-centre/[a-z0-9-]+", alias)
                    or (note is not None and not isinstance(note, str))):
                raise ValueError("Invalid centre link or note")
        except (KeyError, TypeError, AttributeError, ValueError):
            if not name or not fold_name(name):
                unknown_title = True
            skipped.append(dict(row=name or f"Location {pos}", reason="Invalid directory entry"))
            continue
        if fold_name(term) not in fold_name(name) or name in sites:
            raise ValueError("Unrecognised centre name or duplicate")
        sites[name] = (BASE + alias, note)
    meta.update(skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))
    if total > 1:
        meta["candidates"] = list(sites)
        # A town such as Hay is also a fragment of Haymarket. Resolve only a
        # unique whole name on a complete page, never a choice between fragments.
        targets = {fold_name(term) + suffix for suffix in ("", " service centre", " agency")}
        exact = [name for name in sites if fold_name(name) in targets]
        if skipped and (unknown_title or len(exact) != 1 or any(fold_name(r["row"]) in targets for r in skipped)):
            raise ValueError("Incomplete matches. Readable names include " + ", ".join(list(sites)[:5]))
        if total > 50 or len(exact) != 1:
            raise InputError(f"{total} matches. Use a more specific name. Examples include " + ", ".join(list(sites)[:5]))
        name = exact[0]
    elif sites:
        name = next(iter(sites))
    else:
        raise ValueError("No verifiable location")
    url, note = sites[name]
    return name, url, note


def one(pattern, text):
    hits = re.findall(pattern, text, re.S)
    if len(hits) != 1:
        raise ValueError("Missing or repeated centre field")
    return hits[0].strip()


def plain(value):
    # Inline emphasis can start mid-word, as in St Marys' testing notice.
    value = re.sub(r"</?(?:strong|em|a)\b[^>]*>", "", value)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).replace("\u200b", "").split())


def opening_hours(page):
    return one(r'<section class="page-section opening-hours">(.*?)</section>', page)


def schedule(page, today, skipped=None):
    area = opening_hours(page)
    tables = re.findall(r'<dl class="opening-hours__table[^"]*">(.*?)</dl>', area, re.S)
    if len(tables) != 2 or tables[0].count('class="opening-hours--today"') != 1:
        raise ValueError("Expected this week and next week")
    output = []
    if skipped is None:
        skipped = []
    remaining = 7 - today.weekday()
    # On Monday a cached board has only Sunday in its first table.
    rollover = tables[0].count("<dt") == remaining % 7 + 1
    start = today - timedelta(days=rollover)
    day = start
    for table, count in zip(tables, (7 - start.weekday(), 7)):
        cells = re.findall(r'<dt>(.*?)</dt>\s*<dd class="opening-hours__times">(.*?)</dd>', table, re.S)
        if len(cells) != count or table.count("<dt") != count or table.count("<dd") != count:
            raise ValueError("Incomplete week or stale schedule")
        for heading, body in cells:
            weekday = one(r'<span class="opening-hours__day">([^<]+)</span>', heading)
            date = one(r'<span class="opening-hours__date">([^<]+)</span>', heading)
            if weekday != day.strftime("%A") or date != f"{day.day} {day:%B}":
                raise ValueError("Stale or nonconsecutive opening dates")
            items = [plain(x) for x in re.findall(r"<li>(.*?)</li>", body, re.S)]
            if (not items or not all(items) or len(items) != body.count("<li")
                    or WITHDRAWN.search(body)
                    or not re.match(r"^(Open\s+\d|Closed\b)", items[0])
                    or plain(body) != " ".join(items)):
                if day >= today:
                    skipped.append(dict(row=day.isoformat(), reason="Unrecognised hours or notes"))
            elif day >= today:
                output.append(dict(date=day.isoformat(), weekday=weekday, entries=items))
            day += timedelta(days=1)
    if not output:
        raise ValueError("No verifiable opening hours")
    return output


def visit_details(page):
    # Centre pages may introduce the service list with general online information.
    # Agencies show a bare list and some remote sites publish only a qualification.
    details = dict(services=[], service_notes=[], payment_methods=[], accessibility_facilities=[])
    for section in re.findall(r'<section class="page-section">(.*?)</section>', page, re.S):
        if "<h2>Services</h2>" in section:
            section = section.split("<h3>Services available at this location</h3>")[-1]
            if "<h3>View all services</h3>" in section:
                continue
            details["service_notes"] = [plain(x) for x in re.findall(r"<p\b[^>]*>.*?</p>", section, re.S)
                                        if not WITHDRAWN.search(x)]
            key, pattern = "services", r"<ul>(.*?)</ul>"
        elif "<h3>Payment methods</h3>" in section:
            key, pattern = "payment_methods", r"<h3>Payment methods</h3>\s*<ul>(.*?)</ul>"
        elif "<h2>Accessibility facilities</h2>" in section:
            key, pattern = "accessibility_facilities", r'<ul class="facilities">(.*?)</ul>'
        else:
            continue
        listing = re.search(pattern, section, re.S)
        if listing:
            details[key] = [plain(x) for x in re.findall(r"<li\b[^>]*>.*?</li>", listing[1], re.S)
                            if not WITHDRAWN.search(x)]
    return details


def parse(page, name, url, now, skipped=None):
    if (not page.endswith("</html>") or "\ufffd" in page
            or one(r'<link rel="canonical" href="([^"]+)"', page) != url
            or plain(one(r'<h1 id="page-title">(.*?)</h1>', page)) != name):
        raise ValueError("Incomplete or mismatched centre page")
    address = plain(one(r'field-field-store-address [^>]+>\s*<div[^>]*>\s*<p>(.*?)</p>', page))
    modified = one(r'"dateModified":\s*"([^"]+)"', page)
    stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    if not address or stamp.tzinfo is None or stamp > now + timedelta(minutes=5):
        raise ValueError("Missing address or invalid page modification date")
    timezone_name = "Australia/Broken_Hill" if "Broken Hill" in name else "Australia/Sydney"
    if "Lord Howe" in name:
        timezone_name = "Australia/Lord_Howe"
    today = now.astimezone(ZoneInfo(timezone_name)).date()
    notice_pattern = r'<div class="notice [^"]+"[^>]*><div>(.*?)</div></div>'
    alerts = re.findall(notice_pattern, page, re.S)
    if len(alerts) != page.count('<div class="notice ') or any(not plain(a) or "<div" in a for a in alerts):
        raise ValueError("Unrecognised page notices")
    # Plain qualifications can appear beside or instead of embedded notices.
    intro, _ = opening_hours(page).split('<div class="opening-hours__list">')
    qualification = re.sub(notice_pattern, "", intro, flags=re.S).split("</h2>", 1)[-1]
    if plain(qualification):
        alerts.append(qualification)
    if skipped is None:
        skipped = []
    hours = schedule(page, today, skipped)
    if len(hours) + len(skipped) == 7:
        alerts.append("Cached Sunday board covers this week only. Next week is unknown.")
    return dict(name=name, address=address, url=url, timezone=timezone_name,
                page_modified=modified, notices=[plain(a) for a in alerts], hours=hours, **visit_details(page))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", help="distinctive part of the centre or agency name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(BASE + "/service-centre", OWNER, licence=LICENCE)
    meta.update(scope=SCOPE)
    try:
        args = parser.parse_args(argv)
        term = search_name(args.name)
        if not 2 <= len(term) <= 120 or not term.isprintable() or not any(c.isalpha() for c in term):
            raise InputError("Supply 2–120 characters of a location name")
        meta["search_url"] = search_url(term)
        options = dict(allowed_hosts={HOST}, timeout=15, max_bytes=800_000)
        body, _, final = nzfetch.fetch_bytes(meta["search_url"], accept="application/json,*/*",
                                             expect_json=True, **options)
        check_url(meta["search_url"], final)
        data = json.loads(body.decode("utf-8"))
        name, url, note = location(data, term, meta)
        meta["source_url"] = url
        body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
        check_url(url, final)
        page = body.decode("utf-8")
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.isoformat().replace("+00:00", "Z")
        skipped = []
        centre = parse(page.strip(), name, url, now, skipped)
        meta["skipped"].extend(skipped)
        meta.update(partial=bool(meta["skipped"]), skipped_count=len(meta["skipped"]))
        centre["location_note"] = plain(note) if note else None
        meta.update(latest_data=centre["page_modified"], days=len(centre["hours"]))
        payload = result_envelope([centre], meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Australian time zone data required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        payload = error_envelope(6, f"Cannot verify location hours: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{LICENCE}\n{centre['name']} · {centre['address']}\n{url}")
        print(f"Page modified {centre['page_modified']} · retrieved {meta['retrieved_at']}")
        print(f"{centre['timezone']} · {SCOPE}")
        if meta["total_matches"] > 1:
            print("Exact name selected from", meta["total_matches"], "matches")
        if centre["location_note"]:
            print(centre["location_note"])
        for notice in centre["notices"]:
            print(notice)
        for row in centre["hours"]:
            print(row["date"], row["weekday"], " · ".join(row["entries"]))
        for field in ("services", "service_notes", "payment_methods", "accessibility_facilities"):
            if centre[field]:
                print(field.replace("_", " ").capitalize(), " · ".join(centre[field]))
    if "--json" not in argv and meta.get("partial"):
        print("Skipped", meta["skipped_count"], meta["skipped"], file=sys.stderr)
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
