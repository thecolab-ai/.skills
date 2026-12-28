#!/usr/bin/env python3
"""Find Australian Red Rooster and Oporto restaurants and listed weekly trading hours."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402

CHAINS = {"red-rooster": ("Red Rooster", "www.redrooster.com.au"), "oporto": ("Oporto", "www.oporto.com.au")}
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
NOTE = ("No effective date supplied. Regular branch-local times only. Missing days, holiday changes, "
        "current opening and pickup or delivery windows unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def directory(page):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    links = re.findall(r'<a\b[^>]*\shref="/locations/([^"]+)"[^>]*>(.*?)</a>', page, re.S)
    if (len(links) != len(re.findall(r"""\shref\s*=\s*["']/locations/[^"']+["']""", page))
            or "</html>" not in page or not re.search(r"<h1\b[^>]*>\s*Sitemap\s*</h1>", page)
            or re.search(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b|service unavailable|under maintenance""",
                         page, re.I)):
        raise ValueError("Incomplete branch directory")
    branches, skipped, conflicts = {}, [], set()
    repeated = 0
    for pos, (path, markup) in enumerate(links, 1):
        name = " ".join(html.unescape(re.sub(r"<[^>]*>", "", markup)).split())
        if not re.fullmatch("[a-zA-Z0-9-]+/", path) or not name or "\ufffd" in name:
            skipped.append(f"Directory link {pos} ({name or path}): invalid branch")
            continue
        slug = path[:-1]
        if slug.lower().startswith("basemenu") and plain(name).startswith("base menu"):
            skipped.append(f"{slug}: test menu")
        elif slug in conflicts:
            skipped.append(f"{slug}: conflicting name {name}")
        elif slug in branches and branches[slug] != name:
            conflicts.add(slug)
            skipped.extend(f"{slug}: conflicting name {label}" for label in (branches.pop(slug), name))
        elif slug in branches:
            repeated += 1
        else:
            branches[slug] = name
    if not branches:
        raise ValueError("Missing or invalid branch links in directory")
    return branches, repeated, skipped


def detail(page, url, brand, skipped):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete location page")
    raw, = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    obj = json.loads(raw)
    if (obj["@type"] != "Restaurant" or obj["url"] != url or not obj["name"].startswith(brand + " ")
            or obj.get("specialOpeningHoursSpecification")):
        raise ValueError("Mismatched restaurant or changed schedule")
    a = obj["address"]
    if (a["addressCountry"] != "AU" or a["@type"] != "PostalAddress"
            or a["addressRegion"] not in "NSW VIC ACT TAS QLD SA NT WA".split()
            or not a["streetAddress"].strip() or not a["addressLocality"].strip()):
        raise ValueError("Unexpected branch address")
    postcode = a["postalCode"]
    # NT pages can drop a leading zero. Preserve the published string.
    if not re.fullmatch(r"[0-9]{4}", postcode) and not (a["addressRegion"] == "NT"
                                                        and re.fullmatch(r"8[0-9]{2}", postcode)):
        raise ValueError("Unexpected postcode")
    result = dict(name=obj["name"], street=a["streetAddress"], locality=a["addressLocality"],
                  state=a["addressRegion"], postcode_as_printed=postcode)
    phone = obj.get("telephone")
    drive = obj.get("hasDriveThroughService")
    result["telephone"] = phone if isinstance(phone, str) and re.fullmatch(r"\+?[0-9 ()-]{6,20}", phone) else None
    result["drive_through"] = drive if isinstance(drive, bool) else None
    periods = obj["openingHoursSpecification"]
    if not isinstance(periods, list):
        raise ValueError("Invalid weekly schedule")
    hours, invalid = {}, set()
    for pos, spec in enumerate(periods, 1):
        days = spec.get("dayOfWeek") if isinstance(spec, dict) else None
        start, end = (spec.get("opens"), spec.get("closes")) if isinstance(spec, dict) else (None, None)
        if (not isinstance(days, list) or not days or spec.get("@type") != "OpeningHoursSpecification"
                or set(spec) != {"@type", "dayOfWeek", "opens", "closes"}
                or not all(isinstance(t, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d", t)
                           for t in (start, end))):
            skipped.append(f"Schedule {pos} ({days}): invalid hours")
            if isinstance(days, list):
                invalid.update(d for d in days if d in DAYS)
            elif days in DAYS:
                invalid.add(days)
            continue
        for day in days:
            if day not in DAYS or day in hours:
                skipped.append(f"Schedule {pos}: invalid or repeated day {day}")
                if day in DAYS:
                    invalid.add(day)
                continue
            hours[day] = dict(opens=start, closes=end)
            if end <= start:
                hours[day]["note"] = "Closing day unspecified. Do not infer duration."
    for day in invalid:
        hours.pop(day, None)
    if periods and not hours:
        raise ValueError("No verifiable schedule entries")
    result.update(hours=hours, unknown_days=[day for day in DAYS if day not in hours])
    return result


def fetch_text(url, host, *, timeout, max_bytes):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[host], timeout=timeout, max_bytes=max_bytes)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    chains = parser.add_subparsers(dest="chain", required=True)
    for key, (name, _) in CHAINS.items():
        branch = chains.add_parser(key, help=f"{name} restaurants", allow_abbrev=False)
        branch.add_argument("command", choices=["find", "hours"])
        branch.add_argument("query", help="Name fragment for find, unique branch name or slug for hours")
        branch.add_argument("--json", action="store_true")
    brand, host = CHAINS.get(argv[0] if argv else "", CHAINS["red-rooster"])
    url = f"https://{host}/sitemap/"

    def meta():
        rights = "© " + brand + ". All rights reserved."
        if brand == "Red Rooster":
            rights += " Personal non-commercial home use only."
        return provenance(url, brand, licence=rights)

    try:
        args = parser.parse_args(argv)
        brand, host = CHAINS[args.chain]
        url = f"https://{host}/sitemap/"
        query = args.query.strip()
        term = plain(query)
        # A directory name can include S/C. Only the verified slug goes into the URL.
        if not term or (args.command == "hours" and re.search(r"[\\?#]|(?<!\w)/|/(?!\w)", query)):
            raise Invalid("Supply a name fragment or branch slug")
        page = fetch_text(url, host, timeout=15, max_bytes=700_000)
        branches, repeated, skipped = directory(page)
        info = meta()
        info.update(directory=url, total=len(branches), repeated_links=repeated,
                    paging_complete=True, note=NOTE, skipped=skipped)
        if args.command == "find":
            rows = [dict(slug=slug, name=name, url=f"https://{host}/locations/{slug}/")
                    for slug, name in branches.items() if term in plain(name)]
        else:
            matches = [query] if query in branches else [
                slug for slug, name in branches.items() if term in (plain(slug), plain(name))]
            if len(matches) > 1:
                raise Invalid("Multiple branches match. Use an exact slug from find.")
            rows = []
            if matches:
                slug, = matches
                url = f"https://{host}/locations/{slug}/"
                page = fetch_text(url, host, timeout=20, max_bytes=8_000_000)
                rows.append(dict(slug=slug, url=url, directory_name=branches[slug], **detail(page, url, brand, skipped)))
                info.update(meta())
        info.update(returned=len(rows), skipped_count=len(skipped), partial=bool(skipped))
        if not rows:
            if skipped:
                return error_envelope(6, "No verified match in incomplete branch directory", info)
            return error_envelope(2, "No matching branch. Check the name or slug with find.", info)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify branch listing: {exc}", meta())


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *data["meta"].get("skipped", []), file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "unique branch links.", m["note"])
        if m["skipped"]:
            print("Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["slug"], row["name"], row["url"])
            if "hours" in row:
                print(row["street"], row["locality"], row["state"], row["postcode_as_printed"])
                print("Telephone", row["telephone"] or "unknown",
                      "| Drive-through", {True: "yes", False: "no", None: "unknown"}[row["drive_through"]])
                for day in DAYS:
                    h = row["hours"].get(day)
                    print(day, (h["opens"] + " - " + h["closes"] + " " + h.get("note", "")) if h else "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
