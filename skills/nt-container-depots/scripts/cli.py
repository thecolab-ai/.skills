#!/usr/bin/env python3
"""Read historical container collection listings from the NT EPA."""
import unicodedata
import argparse
from datetime import datetime, timezone, timedelta
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://ntepa.nt.gov.au/your-environment/container-deposit-scheme/collection-depots"
OWNER = "Northern Territory Environment Protection Authority"
LICENCE = "Copyright NT Government. See https://nt.gov.au/page/copyright-disclaimer-and-privacy"
ACST = timezone(timedelta(hours=9, minutes=30))
ARNHEM = "East Arnhem Regional Council depots"
MOBILE = "Mobile collection services"
TIWI = "Tiwi Islands depots"
GROOTE = "Groote Eylandt"
SUSPENDED = "Suspended collection services"
SECTIONS = {f"{place} depots" for place in ("Alice Springs", "Barunga", "Borroloola", "Darwin", "Elliott",
            "Katherine", "Mataranka", "Tennant Creek", "Wadeye", "Yulara")} | {ARNHEM, MOBILE, TIWI, GROOTE, SUSPENDED}
NOTE = ("Historical 10 cent directory. Current opening, acceptance and service availability unknown. "
        "Some mobile dates are historical. Keep all dates and conditions. NT times are ACST (UTC+09:30).")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def entry(section, name, location, hours, note=None):
    if not name or not location:
        raise ValueError(f"Incomplete listing in {section}")
    if hours and hours.casefold() == "coming soon":
        note, hours = hours, None
    return dict(section=section, name=name, location=location, published_schedule=hours,
                listing_note=note, current_service="unknown")


def has_hours(parts):
    # A standalone name followed by its address begins the next listing.
    # The publisher can emphasise either names or schedules with bold text.
    if not parts or parts[0][0] != "p" or "Address:" in parts[0][1]:
        return False
    if re.search(r"\b(?:coming soon|closed|daily|noon|midnight)\b|\d\s*(?:[.:]\d\d|am|pm|hrs?|hours?)\b",
                 parts[0][1], re.I):
        return True
    if len(parts) > 1 and parts[1][0] == "p":
        prefix, sep, _ = parts[1][1].partition("Address:")
        if sep and (not prefix or prefix.rstrip(" ·").endswith("Regional Council")):
            return False
    return True


def fixed(section, parts, skipped):
    area, title = None, []
    while parts:
        tag, text = parts.pop(0)
        if tag == "h4":
            if title:
                skipped.append(f"{section} — {' / '.join(title)} (missing address)")
                title = []
            area = text
            continue
        if tag == "h5" and title and text == "Hours":
            skipped.append(f"{section} — {' / '.join(title)} (missing address)")
            title = []
            if has_hours(parts):
                parts.pop(0)
            continue
        if tag != "p":
            raise ValueError(f"Unexpected depot block in {section}")
        prefix, sep, address = text.partition("Address:")
        if prefix.strip():
            title.append(prefix.rstrip(" ·"))
        if not sep:
            continue
        name, title = " / ".join(title), []
        location = address.strip()
        hours = None
        if parts and parts[0] == ("h5", "Hours"):
            parts.pop(0)
            if not has_hours(parts):
                skipped.append(f"{section} — {name or location} (missing hours)")
                continue
            hours = parts.pop(0)[1]
        if not location or not name:
            skipped.append(f"{section} — {name or location or 'unnamed'} (missing address or name)")
            continue
        if area and area.casefold() not in location.casefold():
            location = f"{area} · {location}"
        yield entry(section, name, location, hours)
    if title:
        skipped.append(f"{section} — {' / '.join(title)} (missing address)")


def listings(section, body, skipped=None):
    if skipped is None:
        skipped = []
    if section == ARNHEM:
        rows = [[clean(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S)]
                for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)]
        if (len(rows) < 7 or len(rows) != body.count("<tr") or rows[0] != ["Community", "Opening hours"]
                or "East Arnhem Regional Council Mobile Collection Depot" not in clean(body)):
            raise ValueError("East Arnhem schedule changed")
        for number, row in enumerate(rows[1:], 1):
            if len(row) != 2 or not row[0]:
                label = row[0] if row and row[0] else f"row {number}"
                skipped.append(f"{section} — {label} (incomplete community row)")
                continue
            place, hours = row
            yield entry(section, "East Arnhem Regional Council Mobile Collection Depot", place, hours or None)
        return
    parts = []
    for tag, content in re.findall(r"<(p|h4|h5|li)\b[^>]*>(.*?)</\1>", body, re.S):
        lines = [clean(x) for x in re.split(r"<br\s*/?>", content)]
        text = " · ".join(x for x in lines if x and not x.startswith(("Phone:", "Mobile:")))
        if text and "10 cent redemption" not in text:
            parts.append((tag, text))
    if section == MOBILE:
        caution = " ".join(text for _, text in parts[:2])
        if "approval" not in caution or "travel conditions" not in caution:
            raise ValueError("Mobile conditions missing")
        del parts[:2]
        while parts:
            if parts[0][0] != "h4":
                raise ValueError("Mobile collection schedule changed")
            _, place = parts.pop(0)
            block = []
            while parts and parts[0][0] != "h4":
                block.append(parts.pop(0))
            if ([tag for tag, _ in block[:3]] != ["p", "h5", "p"]
                    or block[1][1] != "Opening hours" or any(tag != "li" for tag, _ in block[3:])):
                skipped.append(f"{section} — {place} (incomplete schedule)")
                continue
            name, _, hours, *dates = [text for _, text in block]
            if "following dates" in hours and not dates:
                skipped.append(f"{section} — {place} (missing dates)")
                continue
            yield entry(section, name, place, " · ".join([hours, *dates]), caution)
    elif section in (GROOTE, TIWI):
        if not parts or "Regional Council" not in parts[0][1]:
            raise ValueError("Island council name missing")
        council = parts.pop(0)[1]
        if section == TIWI and parts and "schedule opening dates" in parts[0][1]:
            parts.pop(0)
        while parts:
            tag, location = parts.pop(0)
            if tag != "p":
                raise ValueError("Island location changed")
            if section == GROOTE:
                heading = parts.pop(0) if parts and parts[0][0] == "h5" else None
                hours = None
                if parts and parts[0][0] == "p" and " - Lot " not in parts[0][1]:
                    hours = parts.pop(0)[1]
                if heading != ("h5", "Hours"):
                    hours = None
            else:
                location, _, hours = location.partition(" · ")
            if " - Lot " not in location or not hours:
                skipped.append(f"{section} — {location} (incomplete island listing)")
                continue
            yield entry(section, council, location, hours)
    else:
        yield from fixed(section, parts, skipped)


def parse(page, today, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if re.search(r"""<(?:a|link)\b[^>]*(?:\brel\s*=\s*["']?next\b|[?&](?:amp;)?page=\d)""", page, re.I):
        raise ValueError("Expected a single directory page")
    dates = re.findall(r'Last updated:</div>\s*<div class="content-footer__cell">\s*([^<]+)</div>', page)
    if len(dates) != 1 or "</html>" not in page:
        raise ValueError("Missing directory update date or incomplete page")
    updated = datetime.strptime(dates[0].strip(), "%d %B %Y").date()
    if updated > today:
        raise ValueError("Future directory date")
    panels = re.findall(r'<button class="au-accordion__title[^"]*"[^>]*>(.*?)</button>\s*'
                        r'<div class="au-accordion__body[^"]*"[^>]*>\s*'
                        r'<div class="au-accordion__body-wrapper">(.*?)</div>', page, re.S)
    if len(panels) != len(SECTIONS) or {clean(name) for name, _ in panels} != SECTIONS:
        raise ValueError("Directory sections missing or changed")
    rows = []
    for name, body in panels:
        section = clean(name)
        if section == SUSPENDED:
            suspension = clean(body)
            if "no collection depots who have suspended services" not in suspension:
                raise ValueError("Suspension notice changed. Check the directory before using listings")
            continue
        before = len(skipped)
        group = list(listings(section, body, skipped))
        count = len(group) + len(skipped) - before
        minimum = {GROOTE: 3, TIWI: 3, MOBILE: 3, ARNHEM: 6, "Alice Springs depots": 4,
                   "Darwin depots": 9, "Mataranka depots": 2}.get(section, 1)
        if (count < max(minimum, body.count("Address:"))
                or (not group and (count > 1 or "Address:" not in body))):
            raise ValueError(f"Missing collection listings for {section}")
        rows.extend(group)
    return updated, rows


def matches(term, text):
    # The same service is written Drop’N’Go and Drop N Go on this page.
    value = plain(text)
    return term in value or term.replace("dropngo", "drop n go") in value.replace("dropngo", "drop n go")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="section, depot, suburb or location substring")
    parser.add_argument("--json", action="store_true")
    skipped = []
    try:
        args = parser.parse_args(argv)
        term = plain(args.find or "")
        if args.find is not None and not term:
            raise InputError("--find must not be blank")
        body, _, final = nzfetch.fetch_bytes(SOURCE, timeout=16, max_bytes=500000, expect_json=False,
                                             allowed_hosts={"ntepa.nt.gov.au"})
        if final != SOURCE:
            raise ValueError("Directory redirected")
        page = body.decode("utf-8")
        now = datetime.now(ACST)
        updated, rows = parse(page, now.date(), skipped)
        found = [r for r in rows if any(matches(term, r[k]) for k in ("name", "section", "location"))]
        if not found and skipped:
            raise ValueError("Cannot verify a match with skipped listings")
        if not found:
            raise InputError("No matching published listing. Service unknown")
        meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=updated.isoformat(), retrieved_at=now.isoformat())
        notice = re.search(r"<p>(Note that collection depots are not required to accept [^<]+)</p>",
                           re.sub(r"<!--.*?-->", "", page, flags=re.S))
        if notice:
            meta["acceptance_note"] = clean(notice[1])
        meta.update(latest_data_kind="directory last updated", total_listings=len(rows) + len(skipped), matched_listings=len(found),
                    paging_complete=True, note=NOTE)
        data = result_envelope(found, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"NT EPA unavailable: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        data = error_envelope(code, message, provenance(SOURCE, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    data["meta"].update(skipped_count=len(skipped), skipped=skipped)
    if skipped and "--json" not in argv:
        print(f"Skipped {len(skipped)} listings — " + " | ".join(skipped), file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} · {SOURCE} · updated {updated} · retrieved {meta['retrieved_at']}")
        print(f"{len(found)} of {meta['total_listings']} listings on one page. {NOTE}")
        if "acceptance_note" in meta:
            print(meta["acceptance_note"])
        for row in found:
            print(f"\n{row['section']} · {row['name']} · {row['location']}")
            print(f"Published schedule · {row['published_schedule'] or 'unknown'}")
            if row["listing_note"]:
                print(row["listing_note"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
