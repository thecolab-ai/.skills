#!/usr/bin/env python3
"""Find projects in the 2024–2026 New Zealand Marsden Fund award tables."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch
from nztime import NZ
from provenance import provenance, result_envelope, error_envelope

HOST = "www.royalsociety.org.nz"
INDEX = "https://" + HOST + "/what-we-do/funds-and-opportunities/marsden/awarded-grants"
PAGES = {"2024": INDEX + "/marsden-fund-awards-2024", "2025": INDEX + "/marsden-fund-awards-2025",
         "2026": "https://" + HOST + "/news/marsden-fund-awards-2026"}
OWNER = "Royal Society Te Apārangi"
HEADER = ["Project ID", "Panel", "Media Title", "Investigator", "Role", "Organisation"]
NOTE = ("Project awards in NZD excluding GST. Organisation names are affiliations of listed investigators. "
        "Institution shares and actual spending are unknown.")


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


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected destination for requested page")
    return raw.decode("utf-8")


def require(ok):
    if not ok:
        raise ValueError("Unexpected Marsden award table")


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def parts(tag, content):
    pattern = re.compile(rf"<{tag}\b[^>]*>(.*?)</{tag}>", re.S)
    matches = pattern.findall(content)
    require(matches and len(matches) == content.count("<" + tag) and not pattern.sub("", content).strip())
    return matches


def parse(page, year):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    require(page.rstrip().endswith("</html>") and "\ufffd" not in page and page.count("<table") == 1)
    require(not re.search(r"""pagination|\brel\s*=\s*['"]?next\b|[?&]page=""", page, re.I))
    heading, = re.findall(r'<h1 class="page-heading">([^<]+)</h1>', page)
    require(heading.casefold() == "marsden fund awards " + year)
    dates = re.findall(r"Published(?: on)? (\d{1,2}) (?:Whiringa-ā-rangi )?([A-Za-z]+ \d{4})", clean(page))
    (day, month_year), = dates
    published = datetime.strptime(day + " " + month_year, "%d %B %Y").date()
    require(str(published.year) == year and published <= datetime.now(NZ).date())
    table, = re.findall(r"<table\b[^>]*>\s*<tbody>(.*?)</tbody>\s*</table>", page, re.S)
    rows = parts("tr", table)
    header = [clean(cell) for cell in parts("td", rows[0])]
    require(header[:-1] == HEADER and header[-1] in ("Funding (ex GST)", "Funding (exc GST)"))
    projects, skipped = [], []
    records = []
    for tr in rows[1:]:
        try:
            records.append([clean(cell) for cell in parts("td", tr)])
        except ValueError:
            # Keep the row boundary, even if its cells cannot be read.
            records.append([""])
    counts = Counter(cells[0] for cells in records)
    project_id = re.compile(year[-2:] + r"-[A-Z]{3}-[0-9]{3}")
    current = None
    project_label = "unidentified"
    listed = total_funding = 0
    amounts_complete = True
    for number, cells in enumerate(records, 2):
        ident = cells[0]
        # A damaged project header must never donate affiliations to its neighbour.
        starts = bool(ident or cells[-1].startswith("$")
                      or (len(cells) == 7 and (cells[1] or cells[2] or cells[-1])))
        if starts:
            current = None
            project_label = ident if project_id.fullmatch(ident) else "unidentified"
            listed += 1
            amount = cells[-1]
            if re.fullmatch(r"\$[1-9][0-9]{0,2}(?:,[0-9]{3})+", amount):
                funding = int(amount[1:].replace(",", ""))
                total_funding += funding
            else:
                amounts_complete = False
                funding = None
        try:
            _, panel, title, investigator, _, org, _ = cells
            require(investigator and org)
            if starts:
                require(project_id.fullmatch(ident) and title and funding)
                require(counts[ident] == 1)
                current = dict(project_id=ident, panel=panel or None, title=title,
                               funding_nzd_ex_gst=funding, organisations=[])
                projects.append(current)
            require(current)
            if org not in current["organisations"]:
                current["organisations"].append(org)
        except ValueError:
            skipped.append(f"{project_label} (table row {number})")
            if len(cells) < 3 or (len(cells) != 7 and any(cells[:3])):
                current = None
    require(projects)
    # Only the 2026 announcement publishes an independent count and total here.
    if year == "2026":
        (n, millions, thousands), = re.findall(
            r"approved funding for ([0-9,]+) projects [^()]*\([^)]*\), totalling \$([0-9]+)\.([0-9]{3}) million",
            clean(page.split("<table")[0]))
        require(listed == int(n.replace(",", "")))
        if amounts_complete:
            require(total_funding == int(millions + thousands) * 1000)
    return projects, published.isoformat(), listed, skipped, amounts_complete


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", choices=PAGES)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--project", help="Full project ID")
    group.add_argument("--panel", help="Full published panel code")
    group.add_argument("--title", help="Part of the published media title")
    group.add_argument("--organisation", help="Part of a listed investigator affiliation")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        url = PAGES[args.year]
        term = plain(next(v for v in (args.project, args.panel, args.title, args.organisation) if v is not None))
        if not term:
            raise Invalid("Supply a nonblank search term.")
        page = fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=700_000)
        projects, published, listed, skipped, amounts_complete = parse(page, args.year)
        if args.project:
            matches = [r for r in projects if plain(r["project_id"]) == term]
        elif args.panel:
            matches = [r for r in projects if plain(r["panel"]) == term]
        elif args.title:
            matches = [r for r in projects if term in plain(r["title"])]
        else:
            matches = [r for r in projects if any(term in plain(o) for o in r["organisations"])]
        meta = provenance(url, OWNER, licence="Royal Society of New Zealand copyright", latest_data=published)
        meta.update(year=args.year, total=listed, matched=len(matches), paging_complete=True,
                    skipped=skipped, skipped_count=len(skipped),
                    funding_total_checked=args.year == "2026" and amounts_complete,
                    independent_total=args.year == "2026", note=NOTE)
        if not matches and skipped:
            return error_envelope(6, "Cannot verify a match with incomplete award rows.", meta)
        if not matches:
            return error_envelope(2, "No matching project in the selected round.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.RateLimited as exc:
        return error_envelope(4, "Rate limited. Stop and wait.", provenance(url, OWNER), retry_after=exc.retry_after)
    except nzfetch.Blocked as exc:
        return error_envelope(4, "Royal Society blocked access. Try a home connection.",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except nzfetch.FetchError:
        return error_envelope(5, "Network error fetching the awards.", provenance(url, OWNER))
    except (ValueError, IndexError):
        return error_envelope(6, "Incomplete or changed Marsden Fund award table.", provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        m = out["meta"]
        print(OWNER, m["year"], f"· {m['matched']} of {m['total']} listed projects · published {m['latest_data']}")
        print(NOTE)
        for r in out["results"]:
            print(r["project_id"], r["panel"] or "panel unknown", r["title"],
                  f"NZD {r['funding_nzd_ex_gst']:,} ex GST", " / ".join(r["organisations"]), sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    if "--json" not in argv and out["meta"].get("skipped"):
        print("Skipped", out["meta"]["skipped_count"], "rows:", ", ".join(out["meta"]["skipped"]), file=sys.stderr)
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
