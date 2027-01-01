#!/usr/bin/env python3
"""Read RNZB's featured shows or performance times for one production."""
import argparse
import unicodedata
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

URL = "https://rnzb.org.nz/"
OWNER = "Royal New Zealand Ballet"
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
NEXT_LINK = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=["'\s])|next(?=[\s/>]))"""


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or invalid label")
    return " ".join(html.unescape(value).split())


def clock(value):
    # RNZB stores wall clocks with a zero offset. Verify each against its rendered label below.
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:00+00:00").replace(tzinfo=nztime.NZ)


def show(node):
    fields = node["showFields"]
    slug = node["slug"]
    start, end = [clock(fields[k]).date() for k in ("openingDate", "closingDate")]
    if not re.fullmatch(SLUG, slug) or start > end:
        raise ValueError("Invalid production")
    return dict(title=text(fields["showTitle"]), slug=slug, url=URL + "show/" + slug,
                first_date=start.isoformat(), last_date=end.isoformat())


def session(item, slug, info):
    if item["sessionShow"]["show"]["node"]["slug"] != slug:
        raise ValueError("Mismatched production")
    options = item["sessionOptions"]
    start = clock(options["date"])
    if not info["first_date"] <= start.date().isoformat() <= info["last_date"]:
        raise ValueError("Performance outside advertised dates")
    label = start.strftime("%a %d %b %Y ") + start.strftime("%I:%M %p").lstrip("0").lower()
    place = options["location"]["node"]
    city, venue = text(place["locationOptions"]["city"]), text(place["title"])
    if any(type(options[k]) is not bool for k in ("cancelled", "soldOut")):
        raise ValueError("Missing performance flags")
    access = options["accessibility"]
    if access is not None and not isinstance(access, list):
        raise ValueError("Unexpected accessibility format")
    row = dict(title=info["title"], city=city, venue=venue, start_nz=start.isoformat(),
               cancelled=options["cancelled"], marked_sold_out=options["soldOut"],
               accessibility_labels=[text(a) for a in access] if access else [],
               extras=[], activity=None, activity_details=None, unknown=[])
    for key, field in (("extras", "extras"), ("optionalField", "activity"),
                       ("optionalFieldTooltip", "activity_details")):
        value = options.get(key)
        if value is None or value == "":
            continue
        try:
            if field == "extras":
                if not isinstance(value, list):
                    raise ValueError("Unexpected session extras")
                row[field] = [text(a) for a in value]
            else:
                row[field] = text(value)
        except ValueError:
            row["unknown"].append(field)
    return row, label


def sessions(node, slug, body, skipped):
    info = show(node)
    if info["slug"] != slug or node["showFields"]["currentSeason"] is not True:
        raise Invalid("No matching current season production. Check list for show slugs.")
    rows = []
    group = node["showSessions"]["sessions"]
    if "pageInfo" in group or not isinstance(group["nodes"], list):
        raise ValueError("Unexpected pagination")
    # A clock at another venue cannot corroborate this performance.
    blocks = re.split(r"<h2\b[^>]*>(.*?)</h2>", body, flags=re.I | re.S)
    remaining = Counter()
    flat = len(blocks) == 1
    for i in range(0, len(blocks), 2):
        heading = " ".join(html.unescape(re.sub("<[^>]+>", " ", blocks[i-1])).split()) if i else None
        visible = " ".join(html.unescape(re.sub("<[^>]+>", " ", blocks[i])).split())
        clocks = re.findall(r"\b[A-Z][a-z]{2} \d{2} [A-Z][a-z]{2} \d{4} \d{1,2}:\d{2} [ap]m\b", visible)
        if flat and clocks:
            heading = visible.partition(clocks[0])[0].strip()
        remaining.update((heading, clock) for clock in clocks)
    for pos, item in enumerate(group["nodes"], 1):
        try:
            row, label = session(item, slug, info)
            place = f"{row['city']} {row['venue']}"
            key = (place, label)
            # Keep conflicting copies together for the duplicate check in parse().
            if key not in remaining:
                raise ValueError("No matching printed clock")
        except (ValueError, KeyError, TypeError, OverflowError):
            options = item.get("sessionOptions") if isinstance(item, dict) else None
            stamp = options.get("date") if isinstance(options, dict) else None
            suffix = f" ({stamp[:16]})" if isinstance(stamp, str) else ""
            skipped.append(f"session {pos}{suffix}")
            continue
        if remaining[key]:
            remaining[key] -= 1
        rows.append(row)
    if sum(remaining.values()) > len(skipped):
        raise ValueError("Extra performances on displayed schedule")
    return sorted(rows, key=lambda row: row["start_nz"])


def parse(raw, slug, skipped):
    page = re.sub(r"<!--.*?-->", "", raw.decode("utf-8"), flags=re.S)
    match = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    if not match or "</html>" not in page[match.end():] or re.search(NEXT_LINK, page, re.I):
        raise ValueError("Incomplete, paged or changed page")
    data = json.loads(match[1])["props"]["pageProps"]["__TEMPLATE_QUERY_DATA__"]
    body = re.sub(r"<(style|script)\b.*?</\1>", "", page[:match.start()], flags=re.S)
    if slug:
        rows = sessions(data["show"], slug, body, skipped)
    else:
        shows = data["shows"]
        if not isinstance(shows["edges"], list):
            raise ValueError("Missing shows")
        links = set(re.findall(r'href="/show/([^"#?]+)"', body))
        rows = []
        for pos, edge in enumerate(shows["edges"], 1):
            try:
                row = show(edge["node"])
                if row["slug"] not in links:
                    raise ValueError("Missing show link")
                rows.append(row)
            except (ValueError, KeyError, TypeError, OverflowError):
                node = edge.get("node") if isinstance(edge, dict) else None
                name = node.get("slug") if isinstance(node, dict) else None
                skipped.append(f"show {pos} ({name})" if isinstance(name, str) else f"show {pos}")
        if "pageInfo" in shows or len(links - {r["slug"] for r in rows}) > len(skipped):
            raise ValueError("Show links and catalogue disagree")
        rows.sort(key=lambda r: r["first_date"])

    def identity(row):
        return (row["venue"], row["start_nz"]) if slug else row["slug"]

    counts = Counter(identity(row) for row in rows)
    skipped.extend(f"duplicate {identity(r)}" for r in rows if counts[identity(r)] > 1)
    rows = [r for r in rows if counts[identity(r)] == 1]
    if skipped and not rows:
        raise ValueError("No verifiable RNZB entries")
    group = data["show"]["showSessions"]["sessions"] if slug else data["shows"]
    count = group.get("totalCount")
    if data.get("errors") or group.get("errors") or (
            "totalCount" in group and (type(count) is not int or count != len(rows) + len(skipped))):
        raise ValueError("RNZB data contains errors or inconsistent totals")
    if not rows and (count != 0 or re.search(
            r"""unable to load|unavailable|maintenance|something went wrong|failed to load|try again|>\s*Next\s*<|href=['"]/show/""", body, re.I)):
        raise ValueError("Cannot verify an empty RNZB programme or schedule")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    index = commands.add_parser("list")
    detail = commands.add_parser("show", allow_abbrev=False)
    detail.add_argument("slug")
    detail.add_argument("--city", help="Exact city name")
    for sub in (index, detail):
        sub.add_argument("--json", action="store_true")
    url = URL
    retry = None
    skipped = []
    try:
        args = parser.parse_args(argv)
        slug, city = getattr(args, "slug", None), getattr(args, "city", None)
        if slug is not None:
            if not re.fullmatch(SLUG, slug) or len(slug) > 120 or (city is not None and not plain(city)):
                raise Invalid("Use a slug from list and a non-empty city")
            url += "show/" + slug
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"rnzb.org.nz"}, max_bytes=3000000, timeout=14)
        if final.rstrip("/") != url.rstrip("/"):
            raise ValueError("Unexpected redirect")
        rows = parse(raw, slug, skipped)
        results = rows if city is None else [r for r in rows if plain(r["city"]) == plain(city)]
        if rows and not results and skipped:
            raise ValueError("Unreadable sessions may hide this city")
        if rows and not results:
            raise Invalid("No such city listed for this production")
        today = nztime.now().date().isoformat()
        for row in results:
            row["past_date"] = (row["start_nz"][:10] if slug else row["last_date"]) < today
        meta = provenance(url, OWNER)
        incomplete = sum(bool(row.get("unknown")) for row in results)
        meta.update(total=len(rows) + len(skipped), returned=len(results), paging_complete=True, as_of_nz=today,
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped or incomplete),
                    timezone="Pacific/Auckland", warning="Single page only. Update date unknown. "
                    "May include past dates. Check RNZB for changes, accessibility and availability.")
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} unverifiable entries: " + ", ".join(skipped)
        if incomplete:
            meta["warning"] += f" Unreadable optional details for {incomplete} performances."
        if not rows:
            meta["warning"] += " None listed. Performance dates unknown."
        return result_envelope(results, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        code, message = 6, f"Cannot verify RNZB programme: {exc}"
    meta = provenance(url, OWNER)
    if skipped:
        meta.update(skipped=skipped, skipped_count=len(skipped), partial=True)
        message += f". Skipped {len(skipped)} entries: " + ", ".join(skipped)
    return error_envelope(code, message, meta, retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{returned} of {total} | NZ dates as of {as_of_nz} | {warning}".format(**meta))
        for row in data["results"]:
            print("Past date | " if row["past_date"] else "", row["title"], end=" | ", sep="")
            if "slug" in row:
                print(row["slug"], row["first_date"], "to", row["last_date"], row["url"])
            else:
                print(row["start_nz"], row["city"], row["venue"], *row["accessibility_labels"],
                      "CANCELLED" if row["cancelled"] else "", "MARKED SOLD OUT" if row["marked_sold_out"] else "")
                for extra in row["extras"]:
                    print("  Extra:", extra)
                if row["activity"] or row["activity_details"]:
                    print(" ", row["activity"] or "", row["activity_details"] or "")
                if row["unknown"]:
                    print("  Unknown:", ", ".join(row["unknown"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
