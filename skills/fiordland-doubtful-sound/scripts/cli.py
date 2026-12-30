#!/usr/bin/env python3
"""Read published RealNZ Doubtful Sound cruise prices and logistics."""
import argparse
from datetime import datetime, timezone, timedelta
import xml.etree.ElementTree as ET
import html
import re
import json
from pathlib import Path
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


URL = "https://www.realnz.com/en/experiences/"
OWNER = "RealNZ"
LICENCE = "Copyright RealNZ. No open licence identified."
PAGES = {"day": "day-cruises/doubtful-sound-wilderness-cruises/",
         "overnight": "overnight-cruises/doubtful-sound-overnight-cruises/"}
INDEX = "https://www.realnz.com/sitemap.xml"
SCOPE = ("From prices in NZD per adult. Season, applicable date, availability and final fare unknown. "
         "Page edit from sitemap, not a fare date. Local times Pacific/Auckland.")


def edit_date(xml, url, now):
    root = ET.fromstring(xml)
    stamp, = [e.findtext("{*}lastmod") for e in root.findall("{*}url") if e.findtext("{*}loc") == url]
    if not stamp:
        raise ValueError("Missing cruise modification date")
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not modified.tzinfo or modified > now:
        raise ValueError("Undated or future cruise page")
    return stamp


def text(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def coach_by_vessel(page):
    connections = {}
    for vessel, rule in (
        ("Fiordland Navigator", "Coach connections available from Queenstown and Te Anau (from October - April only)"),
        ("Milford Wanderer", "No coach connections available"),
    ):
        section, = re.findall(rf"<h3>The {vessel}</h3>(.*?)</ul>", page, re.S)
        items = [plain(text(item)) for item in re.findall(r"<li\b[^>]*>(.*?)</li>", section, re.S)]
        if "<h3" in section or [item for item in items if "coach" in item] != [plain(rule)]:
            raise ValueError(f"Check coach details for {vessel}")
        connections[vessel] = rule
    return connections


def check_cabins(row):
    required = {
        "private_cabins": ("Twin, double or single occupancy", "ensuite bathrooms",
                           "Solo travellers booking a private cabin must pay the sole occupancy rate."),
        "twin_compartments": ("Twin-share accommodation with communal bathroom facilities.",),
        "family_share": ("minimum of two guests per booking.", "Not suitable for infants."),
        "cabin": ("Twin-Share and Double Cabins require two paying guests per cabin.",
                  "Cabins cannot be booked by fewer guests unless booked as a Single Occupancy Cabin."),
        "children": ("may share a cabin with an adult.", "Children must be accompanied by an adult",
                     "twin-share cabin adult fare must be added per child.", "may only travel in:",
                     "A Twin-Share Cabin with two paying adult guests, or A Single Occupancy Cabin",
                     "One adult and one infant cannot be booked together in a Twin-Share or Double Cabin",
                     "Infants do not count as paying guests."),
    }
    for field, conditions in required.items():
        if not all(plain(condition) in plain(row[field]) for condition in conditions):
            raise ValueError(f"Missing or changed overnight conditions for {field}")


def parse(page, topic):
    page = re.sub(r"<!--.*?-->|<(template|script|style)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if (page.count("</html>") != 1 or "\ufffd" in page
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)|[?&]page=""", page, re.I)):
        raise ValueError("Incomplete cruise page")
    night = topic == "overnight"
    title = "Doubtful Sound " + ("Overnight" if night else "Wilderness") + " Cruise"
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if text(heading) != title + "s":
        raise ValueError("Wrong cruise")
    amount, = re.findall(r'<div class="o-pathway__pre-price">From NZD</div>\s*'
                         r'<div class="o-pathway__price-split">\s*'
                         r'<div class="o-pathway__price">\$([1-9]\d*(?:\.\d\d)?)</div>', page)
    blocks = [text(s) for _, s in re.findall(r"<(p|li)\b[^>]*>(.*?)</\1>", page, re.S)]

    skipped = []
    lines = [(plain(s), s) for s in blocks]

    def line(prefix, optional=False):
        key = plain(prefix)
        matches = [s for normal, s in lines if normal.startswith(key)]
        if optional and len(matches) != 1:
            if matches:
                skipped.append(prefix)
            return None
        item, = matches
        return item

    faqs = {}
    for index, card in enumerate(page.split('itemtype="https://schema.org/Question">')[1:], 1):
        header, _, content = card.partition('itemprop="acceptedAnswer"')
        labels = re.findall(r'itemprop="name">(.*?)</div>', header, re.S)
        if len(labels) != 1 or not text(labels[0]):
            skipped.append(f"FAQ {index}")
            continue
        bodies = re.findall(r'itemprop="text">(.*?)</div>', content, re.S)
        body = bodies[0] if len(bodies) == 1 else ""
        faqs.setdefault(plain(text(labels[0])), []).append(body)

    def answer(question, optional=False):
        matches = faqs.get(plain(question), [])
        body = matches[0] if len(matches) == 1 else ""
        if not text(body) or "<div" in body or text(body).endswith(":"):
            if not optional:
                raise ValueError(f"Missing or incomplete FAQ for {question}")
            if matches:
                skipped.append(question)
            return None
        return text(body)

    inclusions = answer(f"How much does the {title} cost?")
    lunch = line("Day-one picnic lunch," if night else "Picnic lunch, pre-ordered")
    fee, = re.findall(r"\(\$([1-9]\d*(?:\.\d\d)?) per person\)", lunch)
    if (not inclusions.startswith(f"The {title} is from NZD ${amount} per adult.")
            or f"(${fee} per person)" not in inclusions or inclusions.count("$") != 2
            or "optional extras" not in inclusions or "Wilmot Pass" not in inclusions):
        raise ValueError("Cruise or lunch prices disagree")
    row = dict(cruise=title, adult_from_nzd=amount, picnic_per_person_nzd=fee,
               inclusions=inclusions, lunch=lunch, duration=line("Duration"),
               coach=line("Coach transport from Queenstown or Te Anau"),
               parking=answer("Is there car parking at Manapouri?", optional=True),
               getting_there=line("All our Doubtful Sound experiences start in Manapouri" if night
                                 else "Manapouri is a", optional=True),
               mobility=line("Accessibility:" if night else "Due to floating wharf access", optional=True))
    if night:
        row.update(picnic_timing=answer("When is the picnic lunch provided?", optional=True),
                   second_day_lunch=line("Lunch on day two", optional=True),
                   luggage=answer("How much luggage can I take on my overnight cruise?", optional=True),
                   accessibility=answer("Is the boat accessible for individuals with impaired mobility?", optional=True),
                   departure=line("The trip leaves Pearl Harbour"),
                   check_in=line("You are required to check in at the RealNZ Visitor Centre"),
                   private_cabins=line("Private cabins:"),
                   twin_compartments=line("Twin sleeping compartments:"),
                   family_share=line("Family Share Cabins:"),
                   coach_by_vessel=coach_by_vessel(page),
                   cabin=answer("How many guests are required per cabin?"),
                   children=answer("Can children or infants share a cabin with an adult?"),
                   kayaking=line("Kayaking age restriction:"), tender=line("Tender Boat age restriction:"))
        check_cabins(row)
        clock = r"(?:1[0-2]|0?[1-9])[.:][0-5]\d[ap]m"
        if (not re.search(rf" at {clock} and returns {clock} the following day", row["departure"])
                or not re.search(r"\b[1-9]\d* mins before your departure", row["check_in"])
                or not re.search(r"at least [1-9]\d* years old", row["kayaking"])
                or not re.search(r"under [1-9]\d*\b.*parent or guardian", row["tender"])
                or not re.search(r"Children aged \d+\s*[-‐-―−]\s*\d+ years", row["children"])
                or not re.search(r"Infants aged \d+\s*[-‐-―−]\s*\d+ months", row["children"])
                or "One night year-round, two nights" not in row["duration"]):
            raise ValueError("Missing overnight conditions")
        single = answer("Can I book an Overnight Cruise for 1 adult and 1 infant?")
        if "this combination cannot currently be booked online" not in single:
            raise ValueError("Check infant booking restrictions")
        row["one_adult_one_infant"] = "One adult with one infant cannot currently be booked online."
        warning = ("The following-day return is for one night. Two-night winter times unknown. "
                   "No child or infant fare inferred.")
        if (plain(row["second_day_lunch"]).rstrip(".") == "lunch on day two of two night cruises"
                and "lunch is not included" in plain(row["picnic_timing"])):
            warning += (" The two-night inclusions list day-two lunch. Check the cruise length covered "
                        "by the picnic FAQ exclusion. Inclusion uncertain.")
    else:
        access = answer("What are the accessibility requirements for the Doubtful Sound Wilderness Cruise?",
                        optional=True)
        row["accessibility"] = access.split("Please reach out")[0].strip() if access else None
        row["check_in"] = line("Begin your adventure at the Manapouri Visitor Centre")
        if (not re.search(r"at least [1-9]\d* minutes before departure", row["check_in"])
                or not re.search(r"until (?:1[0-2]|[1-9])[ap]m the day before", row["lunch"])
                or not re.search(r": \d+(?:\.\d+)? hour cruise, \d+ hours \d+ minutes experience in total", row["duration"])):
            raise ValueError("Missing arrival or duration")
        warning = "No day departure time verified."
        if "8pn" in inclusions:
            warning += " The FAQ prints 8pn. Report the lunch panel separately. Actual deadline unconfirmed."
        elif re.findall(r"until (\d+(?:am|pm)) the day before", inclusions) != re.findall(
                r"until (\d+(?:am|pm)) the day before", row["lunch"]):
            warning += " Lunch deadline not consistent across the FAQ and extras list. Actual deadline unconfirmed."
    if skipped:
        warning += f" Skipped {len(skipped)}: " + ", ".join(skipped) + "."
    return [row], dict(warning=warning, skipped=len(skipped), skipped_names=skipped,
                       date_source=INDEX, currency="NZD", timezone="Pacific/Auckland")


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, timeout=20, allowed_hosts={"www.realnz.com"})
    if final not in (url.rstrip("/"), url.rstrip("/") + "/"):
        raise ValueError("Redirect changed the cruise page associated with the sitemap date")
    return raw.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=PAGES)
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        xml = fetch(INDEX)
        url = URL + PAGES[args.topic]
        now = datetime.now(timezone.utc)
        stamp = edit_date(xml, url, now)
        page = fetch(url)
        rows, details = parse(page, args.topic)
        if now - datetime.fromisoformat(stamp.replace("Z", "+00:00")) > timedelta(days=365):
            details["warning"] += " Page over a year old. Check current prices."
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except (ValueError, ET.ParseError) as exc:
        code, message, retry = 6, f"Source format error: {exc}", None
    else:
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(topic=args.topic, total=len(rows), paging_complete=True, returned=len(rows), scope=SCOPE, **details)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(OWNER, url, "Page modified", stamp, "Retrieved", meta["retrieved_at"])
            print(SCOPE, meta["warning"])
            for key, value in rows[0].items():
                print(key.replace("_", " "), value if value is not None else "unknown", sep=" | ")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER, licence=LICENCE), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
