#!/usr/bin/env python3
"""Read a Victorian scale fish profile by name."""
import argparse
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from urllib.parse import urljoin
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://vfa.vic.gov.au/recreational-fishing/recreational-fishing-guide/catch-limits-and-closed-seasons"
OWNER = "Victorian Fisheries Authority"
CREDIT = "© State of Victoria. Personal, in-house or non-commercial use only."
NOTE = ("Partial guide. Retain all qualifications, location lists and dates. Profile text only. "
        "Images, current closures, protected areas and separate water rules are outside coverage. "
        "No permission to fish is implied. Missing limits remain unknown.")
GUIDES = {"marine": ("marine-and-estuarine-scale-fish", (40,)),
          "freshwater": ("freshwater-scale-fish", (15, 9))}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    text = re.sub(r'(?i)<(?:br\b[^>]*|/(?:li|div|p|h[1-6]))>', '\n', text)
    lines = unescape(re.sub("<[^>]+>", "", text)).splitlines()
    return "\n".join(" ".join(line.split()) for line in lines if line.strip())


def read(url):
    data, _, final = nzfetch.fetch_bytes(url, expect_json=False, timeout=20, max_bytes=1500000,
                                         allowed_hosts={"vfa.vic.gov.au"})
    page = re.sub(r"<!--.*?-->", "", data.decode("utf-8"), flags=re.S)
    relations = re.findall(r"""\brel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    if (final.rstrip("/") != url or "</html>" not in page or "\ufffd" in page
            or any("next" in unescape(rel.strip("'\"")).casefold().split() for rel in relations)
            or re.search(r"pagination|load more|[?&]page=", page, re.I)):
        raise ValueError("Incomplete, redirected or paged VFA guide")
    stamp, = re.findall(r'Page last updated:\s*([^<]+)</li>', page)
    updated = datetime.strptime(stamp.strip(), "%d %b %Y").date()
    age = (datetime.now(ZoneInfo("Australia/Melbourne")).date() - updated).days
    if age < 0:
        raise ValueError("Future VFA page date")
    article, = re.findall(r'<h1 class="title__heading">(.*?)</main>', page, re.S)
    if re.search(r"<(?:del|strike|s|template)\b|line-through|display\s*:\s*none|"
                 r"visibility\s*:\s*(?:collapse|hidden)|<[^>]+\shidden(?=[\s=/>])", article, re.I):
        raise ValueError("Hidden or withdrawn guide content")
    name, body = article.split("</h1>", 1)
    if not clean(name) or body.count("<table") != body.count("</table>"):
        raise ValueError("Missing VFA heading or incomplete tables")
    return updated.isoformat(), clean(name), body, age


def directory(body, base, minima):
    tables = re.findall(r"<table\b.*?</table>", body, re.S)
    if len(tables) != len(minima):
        raise ValueError("Changed scale fish directory")
    entries = {}
    for table, minimum in zip(tables, minima):
        links = re.findall(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', table, re.S)
        if len(links) < minimum or len(links) != table.count("</a>"):
            raise ValueError("Truncated VFA species index")
        for href, label in links:
            name = " ".join(clean(label).split())
            if (not name or name in entries or not href.startswith(base + "/")
                    or not re.fullmatch("[a-z0-9-]+", href[len(base) + 1:])):
                raise ValueError("Unexpected profile link")
            entries[name] = href
    return entries


def profile(name, body, url):
    if not body.count("<table") or re.search(r"<(?:script|iframe|style)\b|(?:row|col)span=", body):
        raise ValueError("Unsupported profile layout")
    before, table = body.split("<table", 1)
    table, after = table.split("</table>", 1)
    # Extra tables may only be image/caption pairs, never another rule table.
    diagrams = re.findall(r"<table\b.*?</table>", after, re.S)
    if len(diagrams) != after.count("<table") or any(not re.fullmatch(
            r"<table\b[^>]*>\s*<tbody>\s*<tr><td><img\b[^>]+></td></tr>\s*"
            r"<tr><td><p>[^<>]+</p></td></tr>\s*</tbody>\s*</table>", d) for d in diagrams):
        raise ValueError("Unexpected additional table")
    rows = re.findall(r'<tr\b[^>]*>(.*?)</tr>', table, re.S)
    fields = []
    for row in rows:
        cells = [clean(c) for c in re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>', row, re.S)]
        if len(cells) != 2 or not all(cells):
            raise ValueError("Incomplete profile field")
        fields.append(dict(label=cells[0], text=cells[1]))
    if (len(rows) < 3 or len(rows) != table.count("</tr>") or len(rows) != table.count("<tr")
            or len(rows) * 2 != table.count("</td>") + table.count("</th>")
            or "common name" not in fields[0]["label"].casefold()
            or not any(re.search("limit|size|season|protect|prohibit|unwanted species", f["label"], re.I) for f in fields)
            and not any("protected species" in f["text"].casefold()
                        or (f["label"].casefold() == "additional information"
                            and f["text"].casefold().startswith("taking or possessing is prohibited."))
                        for f in fields)):
        raise ValueError("Missing VFA profile fields")
    references = clean(table).casefold()
    if re.search(r'<img\b[^>]*\bsrc="[^"]+"', after):
        references = references.replace("see below for map", "")
    if "see below" in references and not clean(after):
        raise ValueError("Missing linked exceptions below profile table")
    links = [urljoin(url, unescape(h)) for h in re.findall(r'<a [^>]*href="([^"]+)"', body)]
    return dict(title=name, introduction=clean(before) or None, fields=fields,
                additional_text=clean(after) or None, links=[h for h in links if h.startswith("https://")])


def lookup(args):
    term = " ".join(args.species.casefold().split())
    if not any(c.isalpha() for c in term):
        raise Invalid("Supply a species name")
    guide, minima = GUIDES[args.water]
    base = URL + "/types-of-fish/" + guide
    date, _, body, index_age = read(base)
    entries = directory(body, base, minima)
    names = [name for name in entries if name.casefold() == term]
    if not names:
        names = [name for name in entries if term in name.casefold()]
    if not names:
        raise Invalid(f"No matching {args.water} profile. Limits unknown. {base}")
    if len(names) != 1:
        raise Invalid("Specify a single directory name from " + " | ".join(names))
    url = entries[names[0]]
    updated, title, body, age = read(url)
    row = profile(title, body, url)
    row["directory_name"] = names[0]
    meta = provenance(url, OWNER, licence=CREDIT, latest_data=updated)
    warnings = [f"{kind} last updated {days} days ago. Current rules unknown."
                for kind, days in (("Directory", index_age), ("Profile", age)) if days > 730]
    meta.update(warnings=warnings, directory=base, directory_updated=date, profiles_listed=len(entries), returned=1,
                total_matches=1, paging_complete=True, partial_coverage=True, notice=NOTE,
                timezone="Australia/Melbourne")
    return result_envelope([row], meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("water", choices=GUIDES)
    parser.add_argument("species", help="exact directory name or unique substring")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except ZoneInfoNotFoundError:
        data = error_envelope(3, "Install tzdata for Australia/Melbourne.", provenance(URL, OWNER))
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"Source unavailable. {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        data = error_envelope(6, f"Unusable VFA profile. {exc}", provenance(URL, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        row, = data["results"]
        print(OWNER, CREDIT, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(row["directory_name"], row["title"], "profile updated", meta["latest_data"], "Victoria local date")
        print(f"1 of {meta['profiles_listed']} profiles. Directory updated {meta['directory_updated']}", meta["directory"])
        for warning in meta["warnings"]:
            print("Warning:", warning)
        print(NOTE)
        if row["introduction"]:
            print(row["introduction"])
        for field in row["fields"]:
            print(field["label"], field["text"], sep=" | ")
        if row["additional_text"]:
            print(row["additional_text"])
        for link in row["links"]:
            print(link)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
