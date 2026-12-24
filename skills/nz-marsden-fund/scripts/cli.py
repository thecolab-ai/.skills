#!/usr/bin/env python3
"""Find projects in the 2024–2026 New Zealand Marsden Fund award tables."""
import argparse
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
    require(page.rstrip().removesuffix("<!-- end cached footer -->").rstrip().endswith("</html>") and "\ufffd" not in page and page.count("<table") == 1)
    require(not re.search(r'pagination|rel="next"|[?&]page=', page, re.I))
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
    projects, seen = [], set()
    for tr in rows[1:]:
        ident, panel, title, investigator, _, org, amount = (clean(cell) for cell in parts("td", tr))
        require(investigator and org)
        if ident:
            require(re.fullmatch(year[-2:] + r"-[A-Z]{3}-[0-9]{3}", ident) and ident not in seen and title)
            require(re.fullmatch(r"\$[1-9][0-9]{0,2}(?:,[0-9]{3})+", amount))
            seen.add(ident)
            projects.append(dict(project_id=ident, panel=panel or None, title=title,
                                 funding_nzd_ex_gst=int(amount[1:].replace(",", "")), organisations=[]))
        else:
            require(projects and not (title or amount or panel))
        orgs = projects[-1]["organisations"]
        if org not in orgs:
            orgs.append(org)
    require(projects)
    # Only the 2026 announcement publishes an independent count and total here.
    if year == "2026":
        (n, millions, thousands), = re.findall(
            r"approved funding for ([0-9,]+) projects [^()]*\([^)]*\), totalling \$([0-9]+)\.([0-9]{3}) million",
            clean(page.split("<table")[0]))
        require(len(projects) == int(n.replace(",", "")))
        require(sum(p["funding_nzd_ex_gst"] for p in projects) == int(millions + thousands) * 1000)
    return projects, published.isoformat()


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", choices=PAGES)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--project", help="Full project ID")
    group.add_argument("--title", help="Part of the published media title")
    group.add_argument("--organisation", help="Part of a listed investigator affiliation")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        url = PAGES[args.year]
        term = next(v for v in (args.project, args.title, args.organisation) if v is not None).strip().casefold()
        if not args.project:
            term = plain(term)
        if not term:
            raise Invalid("Supply a nonblank search term.")
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=700_000)
        projects, published = parse(page, args.year)
        if args.project:
            matches = [r for r in projects if r["project_id"].casefold() == term]
        elif args.title:
            matches = [r for r in projects if term in plain(r["title"])]
        else:
            matches = [r for r in projects if any(term in plain(o) for o in r["organisations"])]
        meta = provenance(url, OWNER, licence="Royal Society of New Zealand copyright", latest_data=published)
        meta.update(year=args.year, total=len(projects), matched=len(matches), paging_complete=True,
                    independent_total=args.year == "2026", note=NOTE)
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
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
