#!/usr/bin/env python3
"""Read AA New Zealand driver licensing listings for personal, non-commercial use."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.aa.co.nz"
URL = ROOT + "/drivers/driver-licences/locations/"
OWNER = "New Zealand Automobile Association"
REGIONS = (
    "Northland", "Auckland Region", "Waikato", "Bay of Plenty", "Gisborne",
    "Hawke's Bay", "Taranaki", "Manawatu-Whanganui", "Greater Wellington",
    "Tasman, Nelson, Marlborough", "West Coast", "Canterbury", "Otago", "Southland",
)
KINDS = {"AA Driver & Vehicle Licensing Agent", "AA Mobile Unit", "Mobile Unit",
         "AA Centre", "AA Auto Centre", "AA Vehicle Testing"}
NOTICE = ("Undated directory. Holiday hours can differ. Visit dates may be past or omit the year. "
          "Current availability unknown. Preserve service restrictions and separate licensing hours.")


class Invalid(Exception):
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


def fold(value):
    # AA's regional navigation uses slashes where the heading uses commas.
    value = re.sub(r"\s*[,/]\s*", " ", plain(value)).strip()
    return re.sub(r"\b(?:mount|mt)\.?(?=\s|$)", "mt", value)


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def town_matches(term, row):
    if term in fold(row["town"]):
        return True
    # Suburb-labelled outlets can have a city only in the address.
    # Match complete locality components to avoid e.g. Thames Street.
    for part in row["address"].split(",")[1:]:
        locality = re.sub(r"\s+\d{4}$", "", fold(part).rstrip("."))
        if term == locality or term + " city" == locality:
            return True
    return False


def outlet(region, heading, body):
    town, _, kind = heading.partition(" - ")
    if not town or "\ufffd" in town or kind not in KINDS or body.count('data-cmp-hook-accordion="panel"') != 1:
        raise ValueError(f"Unknown outlet structure in {region}")
    value = text(body)
    if "\ufffd" in value or value.count("Address") != 1 or value.count("Hours") != 1:
        raise ValueError(f"Missing address or hours in {town}")
    _, rest = value.split("Address")
    address, hours = rest.split("Hours")
    if not address.strip() or not re.match(r"\s*(?:Tue to Fri, |Mon \(Closed\) )?\d{1,2}(?::\d\d)?\s*(am|pm)\b",
                                             hours, re.I):
        raise ValueError(f"Invalid address or hours in {town}")
    mobile = kind.endswith("Mobile Unit")
    if mobile and not re.search(r"scheduled visits?\s+.*?\d", hours, re.I):
        raise ValueError(f"Missing mobile visit details for {town}")
    # Keep the original grouping of dated sessions, lunch breaks and service-specific cutoffs.
    lines = [text(x) for x in re.split(r"</?(?:p|li)\b[^>]*>|<br\b[^>]*>", body)]
    lines = [x for x in lines if x]
    if " ".join(lines) != value:
        raise ValueError("Incomplete outlet text")
    return dict(region=region, town=town, outlet_type=kind, mobile=mobile, address=address.strip(),
                listing=lines)


def parse(page):
    relations = re.findall(r"""\brel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    if ("</html>" not in page or "Driver licensing agent locations" not in page
            or re.search(r"[?&]page=\d", page, re.I)
            or any("next" in html.unescape(rel.strip("'\"")).casefold().split() for rel in relations)):
        raise ValueError("Directory incomplete or changed title")
    titles = list(re.finditer(r"<h[1-4]\b[^>]*>(.*?)</h[1-4]>", page, re.S))
    headings = [text(m[1]) for m in titles]
    first = headings.index(next(iter(REGIONS)))
    end = headings.index("Important information", first)
    rows, counts, skipped = [], {}, []
    occurrences = Counter()
    panels = []
    region = None
    for i in range(first, end):
        heading = headings[i]
        body = page[titles[i].end():titles[i+1].start()]
        if heading in REGIONS:
            if heading in counts or text(body) != "Expand All":
                raise ValueError("Changed region header")
            region = heading
            counts[region] = 0
        else:
            occurrences[region, heading] += 1
            counts[region] += 1
            panels.append((region, heading, body))
    if (tuple(counts) != tuple(REGIONS) or not all(counts.values())
            or len(panels) != page.count('data-cmp-hook-accordion="panel"')):
        raise ValueError("Directory coverage changed. Recheck all regional listings.")
    for region, heading, body in panels:
        try:
            if occurrences[region, heading] > 1:
                raise ValueError("Duplicate outlet")
            rows.append(outlet(region, heading, body))
        except ValueError:
            skipped.append(f"{region}: {heading or 'unnamed outlet'}")
    warning = ""
    if skipped:
        warning = f" Skipped {len(skipped)} unreadable or duplicate outlets: {', '.join(skipped)}. Coverage partial."
    if not rows:
        raise ValueError("No readable outlets." + warning)
    return rows, warning, len(panels)


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--town", help="town label fragment or address locality, e.g. Christchurch")
    parser.add_argument("--region", help="published region name or fragment")
    parser.add_argument("--mobile", action="store_true", help="only mobile units")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence="Personal non-commercial use only")

    try:
        args = parser.parse_args(argv)
        town, region = [fold(x.strip()) if x is not None else None for x in (args.town, args.region)]
        if town == "" or region == "" or not (town or region or args.mobile):
            raise Invalid("Supply a nonblank --town, --region or --mobile")
        if region and not any(region in fold(r) for r in REGIONS):
            raise Invalid("Choose a region from " + ", ".join(REGIONS))
        body, _, final = nzfetch.fetch_bytes(URL, expect_json=False, allowed_hosts={"www.aa.co.nz"},
                                             timeout=12, max_bytes=2_000_000)
        if final != URL:
            raise ValueError("Unexpected destination for the requested AA page")
        page = body.decode("utf-8", "replace")
        rows, warning, total = parse(page)
        selected = [r for r in rows if (not town or town_matches(town, r))
                    and (not region or region in fold(r["region"])) and (not args.mobile or r["mobile"])]
        if not selected and warning:
            raise ValueError("No verified match." + warning)
        if not selected:
            raise Invalid("No matching AA licensing outlet. Check the listed town, region and mobile filter.")
        info = meta()
        info.update(page_date=None, time_zone="Pacific/Auckland", notice=NOTICE + warning, partial=bool(warning),
                    paging_complete=True, total_outlets=total, returned=len(selected))
        holiday = "/drivers/driver-licences/locations/driver-licensing-outlet-christmas-hours/"
        if f'href="{holiday}"' in page:
            info["holiday_hours_url"] = ROOT + holiday
        return result_envelope(selected, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify AA directory: {exc}", meta())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"AA | {m['returned']}/{m['total_outlets']} outlets | Pacific/Auckland | {m['licence']}")
        print(m["notice"])
        if "holiday_hours_url" in m:
            print("Holiday hours", m["holiday_hours_url"])
        for row in data["results"]:
            print(row["region"], row["town"], row["outlet_type"], sep=" | ")
            print(*row["listing"], sep="\n")
        print(f"© {OWNER} | {URL} | retrieved {m['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
