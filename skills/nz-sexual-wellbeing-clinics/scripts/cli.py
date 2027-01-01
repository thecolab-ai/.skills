#!/usr/bin/env python3
"""Read Sexual Wellbeing Aotearoa clinic hours and alert summaries for personal use."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import quote

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Sexual Wellbeing Aotearoa Trust"
HOST = "https://sexualwellbeing.org.nz"
INDEX = HOST + "/find-a-clinic/"
RIGHTS = "Personal use only. Other uses require written permission from Sexual Wellbeing Aotearoa."
NOTICE = ("Live opening status and schedule update date unknown. Check linked alerts before relying on hours. "
          "Closures may override schedules. NZ local time. No year inferred for undated entries. "
          "Unlisted days and exceptions unknown.")
WELLINGTON = HOST + "/wellington/wellington-central/"
ROW = '<div class="o-clinic__appointment-times__item">'
CLOCK = r"(?:1[0-2]|0?[1-9])[:.][0-5]\d[ap]m"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(s):
    return " ".join(html.unescape(s).split())


def key(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.casefold()) if not unicodedata.combining(c))


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"sexualwellbeing.org.nz"}, max_bytes=600000, timeout=22)
    if final.partition("#")[0].rstrip("/") != url.rstrip("/"):
        raise ValueError("Redirect changed the requested page")
    page = body.decode("utf-8", "replace")
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=\d""", page, re.I):
        raise ValueError("Incomplete or paginated page")
    return page


def directory(page):
    # The desktop and mobile menus repeat the same clinic links. Region links have one path segment.
    total, = re.findall(r"We have (\d+) clinics throughout Aotearoa", page)
    if not int(total) and re.search("unavailable|unable to load", page, re.I):
        raise ValueError("Clinic directory unavailable")
    anchors = []
    for attrs, text in re.findall(r'<a\b([^>]*)>([^<]*)</a>', page):
        label = re.search(r'aria-label="(?:North|South) Island Clinics -\s*([^"]*)"', attrs)
        child = "c-dropdown-menu__link-2" in attrs
        if not label and (not child or re.search(r'aria-label="[^"]+"', attrs)):
            continue
        link = re.search(r'\bhref="([^"]*)"', attrs)
        path = html.unescape(link[1]) if link else ""
        if not child and re.fullmatch(r"/[\w-]+", path):
            continue
        anchors.append((clean(label[1]) if label else "", path, clean(text)))
    if (not anchors and "c-dropdown-menu__link-2" in page) or len(anchors) != int(total):
        raise ValueError("Clinic links disagree with the published directory count")
    rows, skipped, seen = [], [], set()
    for pos, (name, path, text) in enumerate(anchors, 1):
        if (not name or "\ufffd" in name or not re.fullmatch(r"/[\w-]+/[\w-]+", path)
                or key(name).replace(" ", "-") != key(path.split("/")[-1])
                or path in seen):
            skipped.append(f"Directory row {pos} ({name or text or path})")
            continue
        seen.add(path)
        rows.append(dict(clinic=name, url=HOST + quote(path) + "/"))
    return rows, skipped


def alerts(page):
    items = re.findall(r'<a class="c-alert__message-link [^"]*" href="(/alerts#[\w-]+)"[^>]*>\s*'
                       r'<span class="c-alert__message-label">[^<]*</span>\s*'
                       r'<span class="c-alert__message-summary">([^<]+)</span>', page)
    if (len(items) != page.count('c-rich-text--alert')
            or len(items) != page.count('class="c-alert__message-link ')
            or len(items) != page.count('class="c-alert__message-summary"')
            or any(not clean(label) or "\ufffd" in label for _, label in items)):
        raise ValueError("Unreadable alert. Check the clinic page directly")
    return [dict(summary=clean(label), url=HOST + path) for path, label in items]


# Clinics publish regular hours, so a blank section is unverified rather than "none".
BLANK_HOURS = "Open hours (blank section)"
BLANK_HOLIDAY = "Holiday hours (blank section)"


def valid_hours(value):
    if value == "Closed":
        return True
    times = re.fullmatch(rf"({CLOCK})\s*[-‐‑‒–—−]\s*({CLOCK})", value, re.I)
    if not times:
        return False
    start, end = [datetime.strptime(t.replace(".", ":"), "%I:%M%p") for t in times.groups()]
    return start < end


def accessibility(page, skipped):
    marker = "o-clinic__accessibility-content"
    if marker not in page:
        return None
    blocks = re.findall(r'<div class="o-clinic__accessibility-content[^"]*">(.*?)</div>', page, re.S)
    if len(blocks) == 1 and re.fullmatch(r"(?:\s*<p>[^<]*</p>)+\s*", blocks[0]):
        text = clean(re.sub(r"</?p>", " ", blocks[0]))
        if text and "\ufffd" not in text:
            return text
    skipped.append("accessibility")
    return None


def matches_clinic(row, term):
    name = plain(row["clinic"])
    return term in (name, name + " clinic") or (term == "wellington clinic" and row["url"] == WELLINGTON)


def schedule(page, selected):
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    title, = re.findall(r'<h1 class="c-hero__heading [^"]*">([^<]+)</h1>', page)
    expected = {key(selected["clinic"])}
    if selected["url"] == WELLINGTON:
        expected.add("wellington")
    clinic, _, region = key(clean(title)).partition(" clinic - ")
    if (quote(html.unescape(canonical), safe=":/%") != selected["url"].rstrip("/")
            or not region or clinic not in expected):
        raise ValueError("Unexpected clinic page")
    notices = alerts(page)
    addresses = re.findall(r'<div class="o-clinic-overview__address [^"]*">([^<]*(?:<br\s*/>[^<]*)*)</div>', page)
    address = clean(re.sub(r"<br\s*/>", " ", addresses[0])) if len(addresses) == 1 else None
    skipped = []
    if not address or "\ufffd" in address:
        skipped.append("address")
        address = None
    headings = re.split(r'<div class="t-body-copy  t-semi-bold  u-mb-3">(Open hours|Holiday hours)\s*</div>', page)
    if headings[1::2] not in (["Open hours"], ["Open hours", "Holiday hours"]):
        raise ValueError("Changed hours headings")
    if page.count('class="o-clinic__appointment-times ') != len(headings[1::2]):
        raise ValueError("Hours table without a matching heading")
    rows = []
    row_count = 0
    empty_sections = []
    for section, block in zip(headings[1::2], headings[2::2]):
        prefix, *parts = block.split(ROW)
        row_count += len(parts)
        if not parts:
            if (not re.search(r'class="o-clinic__appointment-times [^"]*">\s*</div>', block)
                    or re.search("unavailable|unable to load", block, re.I)):
                raise ValueError("Incomplete " + section)
            empty_sections.append(section)
            skipped.append(BLANK_HOURS if section == "Open hours" else BLANK_HOLIDAY)
        if prefix.count('class="o-clinic__appointment-times ') != 1:
            raise ValueError("Missing or changed " + section)
        for pos, part in enumerate(parts, 1):
            pair = re.match(r"\s*<div>([^<]*)</div>\s*<div>([^<]*)</div>\s*</div>", part)
            label, hours = map(clean, pair.groups()) if pair else ("", "")
            if not label or "\ufffd" in label or not valid_hours(hours):
                skipped.append(f"{section} row {pos} ({label or 'unknown day'})")
                continue
            rows.append(dict(section=section, day=label, hours=hours))
    if page.count("o-clinic__appointment-times__item") != row_count:
        raise ValueError("Unexpected schedule rows")
    details = dict(**selected, title=clean(title), address=address, alerts=notices,
                   accessibility=accessibility(page, skipped),
                   holiday_section="Holiday hours" in headings[1::2])
    return rows, skipped, details, empty_sections


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--clinic", help="directory name with optional Clinic suffix, ignoring case and macrons")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    meta = provenance(url, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        if args.clinic is not None and not plain(args.clinic):
            raise Invalid("Enter a clinic name or omit --clinic to list names")
        index = fetch(INDEX)
        rows, skipped = directory(index)
        site_alerts = alerts(index)
        total = len(rows) + len(skipped)
        details = {"alerts": site_alerts}
        empty_sections = []
        if total and args.clinic:
            term = plain(args.clinic)
            matches = [r for r in rows if matches_clinic(r, term)]
            if not matches and not skipped:
                raise Invalid("No matching clinic. Omit --clinic to list directory names")
            if len(matches) != 1:
                raise ValueError("Cannot identify a unique clinic in the directory")
            url = matches[0]["url"]
            meta = provenance(url, OWNER, licence=RIGHTS)
            rows, errors, details, empty_sections = schedule(fetch(url), matches[0])
            details["alerts"] = site_alerts + [a for a in details["alerts"] if a not in site_alerts]
            total = len(rows) + sum(e not in ("address", "accessibility", BLANK_HOURS, BLANK_HOLIDAY) for e in errors)
            skipped.extend(errors)
        meta = provenance(url, OWNER, licence=RIGHTS)
        meta.update(directory=INDEX, updated_date=None, timezone="Pacific/Auckland", notice=NOTICE,
                    total=None if empty_sections else total, returned=len(rows),
                    paging_complete=not empty_sections, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, **details)
        if not rows and (total or skipped):
            return error_envelope(6, "No readable clinic results", meta)
        if not total:
            meta["notice"] = "No clinics listed. Availability unknown. " + NOTICE
        elif empty_sections:
            meta["notice"] = "Blank schedule for " + ", ".join(empty_sections) + ". Availability unknown. " + NOTICE
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify clinic information: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(RIGHTS, m["notice"])
        if "title" in m:
            print(m["title"], m["address"] or "Address unknown")
        for a in m["alerts"]:
            print("Alert", a["summary"], a["url"])
        if m.get("accessibility"):
            print("Accessibility", m["accessibility"])
        if "title" in m and not m["holiday_section"]:
            print("Holiday hours section unlisted")
        total = m["total"] if m["total"] is not None else "unknown"
        print(m["returned"], "of", total, "entries, one page")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(*row.values(), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
