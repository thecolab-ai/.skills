#!/usr/bin/env python3
"""Read the NSW Department of Education list of public preschools."""
import unicodedata
import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "education.nsw.gov.au"
URL = (f"https://{HOST}/teaching-and-learning/curriculum/early-learning/"
       "public-preschools/list-of-public-preschools")
DISTANCE = "/teaching-and-learning/unique-settings/distance-education/distance-education-preschool"
ENROLMENT = "/teaching-and-learning/curriculum/early-learning/public-preschools/enrolment"
OWNER = "NSW Department of Education"
CREDIT = "© State of New South Wales (Department of Education), 2023. CC BY 4.0 with exclusions"
GROUPS = {
    "designated": "Preschools designated specifically for Aboriginal children",
    "community": "Preschools established to service communities with high numbers of Aboriginal children",
    "other": "Other public preschools",
    "distance": "Distance education",
}
NOTICE = ("Department directory only. Group headings do not establish enrolment eligibility. "
          "No vacancy, opening or website availability checks.")


def read_page(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if final.partition("#")[0].rstrip("/") != url.rstrip("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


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


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def single(pattern, text):
    hits = re.findall(pattern, text, re.S)
    if len(hits) != 1:
        raise ValueError("Missing or repeated directory field")
    return hits[0]


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.urls.extend(value for key, value in attrs if key == "href" and value)


def links(fragment):
    parser = Links()
    parser.feed(fragment)
    parser.close()
    return parser.urls


def listing(item, group):
    name = clean(item)
    if not name or "\ufffd" in name or re.search(r"<(?:del|s|strike)\b|line-through", item, re.I):
        raise ValueError("Unverified listing name")
    link = None
    if group == "distance":
        if "<" in item:
            raise ValueError("Changed distance service markup")
    else:
        href, = links(item)
        if (len(re.findall(r"<a\b", item)) != 1 or item.count("</a>") != 1
                or not re.fullmatch(r"https://(?:[a-z0-9-]+\.schools\.nsw\.gov\.au|www\.birraleegalgoondi\.com\.au)"
                                    r"/[/A-Za-z0-9-]*(?:\?nocache=\d+)?", href)):
            raise ValueError("Unexpected school link")
        link = href.split("?")[0]
    return dict(name=name, group=GROUPS[group], school_url=link,
                program_url=f"https://{HOST}{DISTANCE}" if group == "distance" else None)


def matches_name(row, term):
    label = plain(row["name"])
    if term in label:
        return True
    # Directory headings supply the context for short in-person school labels.
    # Require the entire school label so "Dubbo" cannot imply "Dubbo West".
    if row["school_url"]:
        school = label.partition(" (")[0]
        return bool(school and re.fullmatch(re.escape(school) + r" (?:public school|(?:public )?pre ?school)", term))
    return False


def parse(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page or re.search(r"""rel=['"]next['"]|class="[^"]*pagination""", page, re.I)):
        raise ValueError("Incomplete or paginated directory")
    stamp = single(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp).date()
    visible = single(r"Last updated:</strong>\s*([^<]+)</p>", page)
    if datetime.strptime(visible.strip(), "%d-%b-%Y").date() != modified or modified > today:
        raise ValueError("Future or conflicting directory dates")
    main = single(r'<h1>List of public preschools</h1>(.*?)<h2[^>]*>Page metadata</h2>', page)
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", main, flags=re.S)
    if [clean(x) for x in parts[1::2]] != list(GROUPS.values()) or "<li>" in parts[0]:
        raise ValueError("Unexpected public preschool groups")
    rows, skipped = [], []
    for group, section in zip(GROUPS, parts[2::2]):
        # The final group is followed by related pages and topic tags.
        if group == "distance":
            section = section.split("<h4", 1)[0]
        if group == "distance" and DISTANCE not in links(section):
            raise ValueError("Missing distance education program link")
        lists = re.findall(r"<ul\b[^>]*>(.*?)</ul>", section, re.S)
        items = re.findall(r"<li\b[^>]*>(.*?)</li>", section, re.S)
        if (any(not re.search(r"<li\b", block) for block in lists) or len(lists) != (4 if group == "other" else 1)
                or len(items) != len(re.findall(r"<li\b", section)) or len(items) != section.count("</li>")):
            raise ValueError("Incomplete directory section")
        for pos, item in enumerate(items, 1):
            try:
                rows.append(listing(item, group))
            except ValueError as exc:
                skipped.append(dict(group=group, position=pos, name=clean(item) or None, reason=str(exc)))
    if skipped and not rows:
        raise ValueError("No verifiable listings")
    enrolment = f"https://{HOST}{ENROLMENT}" if ENROLMENT in links(main) else None
    return modified.isoformat(), rows, skipped, enrolment


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="part of published school or preschool name")
    parser.add_argument("--group", choices=GROUPS, help="directory section")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        term = plain(args.name or "")
        if args.name is not None and not term:
            raise Invalid("Enter nonblank name text")
        page = read_page(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        stamp, rows, skipped, enrolment = parse(page, today)
        matches = [r for r in rows if matches_name(r, term)
                   and (not args.group or GROUPS[args.group] == r["group"])]
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=stamp)
        if enrolment:
            meta["enrolment_url"] = enrolment
        meta.update(total=len(rows)+len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, notice=NOTICE)
        if (today - datetime.fromisoformat(stamp).date()).days > 400:
            meta["notice"] += " Directory over 400 days old."
        if not matches:
            if any(not args.group or item["group"] == args.group for item in skipped):
                return error_envelope(6, "Skipped entries may match the filters.", meta)
            return error_envelope(2, "No matching readable listing. Availability unknown.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify NSW preschool directory: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if m.get("partial"):
            print("Unknown entries", m["skipped"], file=sys.stderr)
    else:
        print("{licence}\n{source_url}\nUpdated {latest_data} | retrieved {retrieved_at} | {returned} of {total}".format(**m))
        print(m["notice"])
        if m.get("enrolment_url"):
            print("Department enrolment information", m["enrolment_url"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["name"], row["group"], row["school_url"] or "Program page " + row["program_url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
