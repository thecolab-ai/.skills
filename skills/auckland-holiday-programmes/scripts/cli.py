#!/usr/bin/env python3
"""Read Auckland Council's leisure centre holiday programme listings."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://www.aucklandleisure.co.nz"
INDEX = ROOT + "/school-holiday-programmes-for-kids-and-teens/"
OWNER = "Auckland Council Pools and Leisure"
NOTE = ("Directory listing only. No independent total or update date. Confirm the schedule at the centre.")
DETAIL = ("Centre page only. The PDF may distinguish structured hours from advertised activities. "
          "Check it for individual days, activities and prices. "
          "Closures, availability, enrolment status and page update date unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.aucklandleisure.co.nz"}, timeout=15, max_bytes=850_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def fold(value):
    return plain(value)


def page(url):
    body = fetch_text(url)
    if not body.rstrip().endswith("</html>") or "\ufffd" in body or re.search(
            r"""\bhref\s*=\s*["']?[^"'\s>]*(?:\?|&(?:amp;)?)page=\d+|"""
            r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])|class="[^"]*(?:pagination|load-more)""", body, re.I):
        raise ValueError("Incomplete or paged listing")
    return re.sub("<!--.*?-->", "", body, flags=re.S)


def centres(body, skipped=None):
    grid, = re.findall(r"Our school holiday programme locations</h2>(.*?)</section>", body, re.S)
    if not grid.strip() or re.fullmatch(
            r'\s*</div>\s*</div>\s*<div [^>]*data-content-element-type-alias="relatedPagesBlockElement"[^>]*>'
            r'\s*<div class="pattern-card-2-row m-b-3">\s*(?:<div class="card"></div>\s*)*(?:</div>\s*){4}', grid):
        return []
    prefix, *cards = grid.split('<div class="card card-shadow">')
    if not cards or clean(prefix) or grid.count('card-inner-wrap') > len(cards):
        raise ValueError("Missing or unexpected location grid")
    rows = []
    for number, card in enumerate(cards, 1):
        links = re.findall(r'<a href="(/locations/[a-z0-9-]+)#programmes" class="card-inner-wrap">(.*?)</a>', card, re.S)
        titles = re.findall(r'<h4 class="card-title">(.*?)</h4>', card, re.S)
        name = clean(titles[0]) if len(titles) == 1 else ""
        content = links[0][1] if len(links) == 1 else ""
        addresses = re.findall(r'</h4>\s*<p>(.*?)</p>', content, re.S)
        if (not name or len(addresses) != 1 or not clean(addresses[0])
                or re.search(r"<(?:s|strike|del)\b|line-through", content, re.I)):
            if skipped is not None:
                skipped.append(name or (links[0][0] if links else f"card {number}"))
            continue
        rows.append(dict(centre=name, address=clean(addresses[0]), url=ROOT + links[0][0] + "#programmes"))
    if not rows or len({r["url"] for r in rows}) != len(rows):
        raise ValueError("No verifiable cards or duplicate centre")
    return rows


def block(body, title):
    value, = re.findall(r"<h[34]>" + title + r"(?:&nbsp;|\s)*</h[34]>(.*?)(?=</div>|<h[34])", body, re.S)
    return clean(value)


def programme_range(dates, label, path, today):
    (season, start, end), = re.findall(r"^(\w+) school holiday programme dates: (.+) to (.+)$", dates)
    (first, last), = re.findall(r" " + season + r" Holiday Programme (20\d\d)(?:\s*[-–]\s*(\d{2,4}))?$", label)
    years = [int(first)]
    if last:
        if last not in (str(int(first) + 1), str(int(first) + 1)[2:]):
            raise ValueError("Unexpected schedule years")
        years.append(int(first) + 1)

    suffix = "-" + first
    if last:
        suffix += rf"-(?:{years[-1]}|{str(years[-1])[2:]})"
    if not re.search(f"-{season.lower()}-holiday-programme{suffix}" + r"\.pdf$", path):
        raise ValueError("Schedule URL disagrees with the season or years")

    def resolve(text):
        weekday, day_month = text.split(" ", 1)
        options = [datetime.strptime(f"{day_month} {year}", "%d %B %Y").date() for year in years]
        day, = [v for v in options if v.strftime("%A") == weekday]
        return day

    begin, finish = resolve(start), resolve(end)
    if not 0 <= (finish - begin).days <= 90:
        raise ValueError("Inconsistent programme dates")
    return season, begin.isoformat(), finish.isoformat()


def programme(body, centre, today):
    title, = re.findall(r"<title>(.*?)</title>", body, re.S)
    if clean(title) != centre["centre"]:
        raise ValueError("Unexpected centre page")
    panel, = re.findall(r'id="collapseprogrammes"[^>]*>(.*?)(?=id="collapse|</html>)', body, re.S)
    section = re.split(r"<h[34]>Enquiries and enrolment", panel, maxsplit=1)[0]
    if re.search(r"<(?:s|strike|del)\b|line-through", section, re.I):
        raise ValueError("Withdrawn programme information")
    text = clean(section)
    if not text.startswith("School holiday programme ") or "Our prices" not in text:
        raise ValueError("Missing holiday programme")
    # An explicit closure in the programme panel supersedes undated seasonal details.
    paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", section, re.S)]
    closures = [p for p in paragraphs if "temporarily closed" in p.lower()]
    if closures:
        notice, = closures
        if not fold(notice).startswith(fold(centre["centre"]) + " is temporarily closed"):
            raise ValueError("Unclear centre closure")
        relocation = next((p for p in paragraphs if "relocate" in p.lower()), "")
        return dict(centre, closure_notice=(notice + " " + relocation).strip(), ages_years=None,
                    hours=None, advertised_dates=None, start=None, end=None, schedule_title=None,
                    schedule_url=None, enrolment_channel=None, enrolment_note="Current programme unknown.")
    age, = set(re.findall(r"\b(\d+ to \d+)[ -]year[ -]olds", text))
    hours = block(section, "Hours")
    times = re.findall(r"\b(?:1[0-2]|[1-9])(?:[.:][0-5]\d)?(?:am|pm)\b", hours, re.I)
    if len(times) != (4 if "activities" in hours.lower() else 2):
        raise ValueError("Missing programme hours")
    dates = block(section, "Upcoming programme dates")
    schedules = re.findall(r'<a href="(/media/[a-z0-9/-]+\.pdf)" class="card-inner-wrap">(.*?)</a>', section, re.S)
    if len(schedules) != 1:
        raise ValueError("Missing or ambiguous programme PDF. This centre may list an old season.")
    path, card = schedules[0]
    label, = re.findall(r'<span class="download"><span>(.*?)</span>', card, re.S)
    label = clean(label)
    season, start, end = programme_range(dates, label, path, today)
    name = re.sub(r" (?:pool and )?leisure centre$| community centre and library$", "", fold(centre["centre"]))
    # The council abbreviates Moana Nui-a-Kiwa to Moana Nui in filenames only.
    slug = name.replace(" ", "-")
    allowed = {slug, "moana-nui"} if slug == "moana-nui-a-kiwa" else {slug}
    file_centre = path.split("/")[-1].split(f"-{season.lower()}-holiday-programme-")[0]
    if fold(label).split(f" {season.lower()} holiday programme ")[0] != name or file_centre not in allowed:
        raise ValueError("Schedule does not match the selected centre")
    intro = re.findall(r"<h[34]>Enquiries and enrolment(?:&nbsp;|\s)*</h[34]>\s*<ul>(.*?)</ul>", panel, re.S)
    items = re.findall(r"<li>(.*?)</li>", intro[0], re.S) if len(intro) == 1 else []
    channel = None
    if (len(items) >= 2 and not re.search(r"<(?:s|strike|del)\b|line-through", intro[0], re.I)
            and f"for the {season.lower()} holidays" in clean(items[0]).lower()):
        method = clean(items[1])
        if "only accept enrolments in-person" in method:
            channel = "in person only"
        elif method.startswith("We accept enrolments in-centre and via email to "):
            channel = "in centre or by email"
    return dict(centre, ages_years=age, hours=hours, advertised_dates=dates, start=start, end=end,
                schedule_title=label, schedule_url=ROOT + path, enrolment_channel=channel,
                enrolment_note=None if channel else "Unknown. Enrolment text may refer to another season.")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--centre", type=str.strip, help="unique centre name or address fragment")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.centre is not None and not fold(args.centre):
            raise Invalid("Enter a centre name")
        skipped = []
        rows = centres(page(INDEX), skipped)
        count = len(rows)
        warning = NOTE
        if not count:
            warning += " None listed. Programme availability unknown."
        elif args.centre:
            term = fold(args.centre)
            matches = [r for r in rows if term in fold(r["centre"])]
            # An incomplete card can hide a second match for the same address.
            if skipped and (not matches or any(term in fold(name) for name in skipped)):
                raise ValueError("Cannot verify selection. Incomplete cards: " + ", ".join(skipped))
            if not matches:
                matches = [r for r in rows if term in fold(r["address"])]
            if len(matches) != 1:
                raise Invalid("Supply a unique centre name or address from the directory")
            url = matches[0]["url"].split("#")[0]
            today = datetime.now(NZ).date()
            rows = [programme(page(url), matches[0], today)]
            warning = DETAIL
            if rows[0].get("closure_notice"):
                warning = "Centre reports a temporary closure. Programme dates and location unconfirmed."
            elif rows[0]["end"] < today.isoformat():
                warning = "Expired programme. Current dates unknown. " + warning
        meta = provenance(url, OWNER, licence="© Auckland Council")
        if skipped:
            warning += f" Skipped {len(skipped)}: " + ", ".join(skipped)
        start = rows[0].get("start") if rows else None
        meta.update(directory_count=count, returned=len(rows), paging_complete=not skipped,
                    skipped_count=len(skipped), skipped=skipped,
                    latest_data=start, date_basis="programme start" if start else "unknown",
                    time_zone="Pacific/Auckland", warning=warning)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify holiday programmes: {exc}", provenance(url, OWNER))


def main(argv):
    result = lookup(argv)
    print(json.dumps(result, ensure_ascii=False))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
