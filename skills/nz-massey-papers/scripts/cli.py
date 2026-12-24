#!/usr/bin/env python3
"""Read Massey University's administrative and withdrawal dates by paper and year."""
import argparse
from datetime import date, datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.massey.ac.nz"
INDEX = "https://" + HOST + "/cms_sitemap.xml"
ROOT = "https://" + HOST + "/study/courses/"
ZONE = "Pacific/Auckland"
CREDIT = "© Massey University. Non-commercial use only unless otherwise permitted."
NOTE = ("Administrative dates only. Offerings may change without notice. "
        "Check with Massey before relying on withdrawal dates or planning enrolment.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], max_bytes=5000000, timeout=20)
    if final != url:
        raise ValueError("Unexpected redirect")
    return body.decode("utf-8-sig")


def course_url(xml, code):
    root = ET.fromstring(xml)
    namespace, _, tag = root.tag.rpartition("}")
    ns = namespace + "}"
    if not namespace.endswith("//www.sitemaps.org/schemas/sitemap/0.9") or tag != "urlset" or len(root) >= 50000:
        raise ValueError("Unexpected or potentially split course index")
    courses = []
    matches = []
    for node in root:
        loc = node.findtext(ns + "loc")
        if node.tag != ns + "url" or not loc:
            raise ValueError("Incomplete sitemap")
        if loc.startswith(ROOT) and loc != ROOT:
            if re.fullmatch(r"[a-z0-9-]+-[0-9]{6}/", loc[len(ROOT):]):
                courses.append(loc)
                if loc.endswith("-" + code + "/"):
                    matches.append((loc, node.findtext(ns + "lastmod")))
            elif code in loc:
                raise ValueError("Unrecognised paper URL")
    if not courses or len(matches) > 1:
        raise ValueError("Missing or ambiguous course index")
    if not matches:
        raise Invalid("No matching paper code in the public course index")
    url, modified = matches[0]
    return url, date.fromisoformat(modified).isoformat() if modified else None


def read_page(page, code):
    if ('</html>' not in page or re.search(r"""rel=["']next["']|[?&]page=""", page, re.I)
            or not re.search(r'<span class="pre-title-text">\s*' + code + r'\s*</span>', page)):
        raise ValueError("Incomplete page or wrong course code")
    title, = re.findall(r'<span class="page-title__text page-title__text--primary">([^<]+)</span>', page)
    title = " ".join(unescape(title).split())
    if not title:
        raise ValueError("Missing paper title")
    scripts = re.findall(r'<script id="course-offerings" type="application/json">(.*?)</script>', page, re.S)
    if ">No offerings available</h2>" in page:
        if scripts:
            raise ValueError("Conflicting availability")
        raise Invalid(f"{title} has no offerings available on the public page")
    if len(scripts) != 1 or page.count('data-component="course-offerings"') != 1:
        raise ValueError("Missing or repeated course offerings")
    items = json.loads(scripts[0])
    if not isinstance(items, list) or not items:
        raise ValueError("Unexpected or empty offering data")
    return title, items


def offering(item, today):
    label = item["semester_label"]
    location = item["full_location"]
    mode = item["delivery_mode"]
    if not all(isinstance(s, str) and s.strip() and "<" not in s for s in (label, location, mode)):
        raise ValueError("Missing offering label")
    start, end, without, final = [
        datetime.strptime(item["dates"][k], "%d %B %Y").date()
        for k in ("start", "end", "withdrawal_without_penalty", "withdrawal_with_penalty")
    ]
    if not (start.year == item["year"] and start <= without <= final <= end):
        raise ValueError("Inconsistent dates")
    return dict(location=location, semester=label, delivery_code=mode,
                administrative_start=start.isoformat(), administrative_end=end.isoformat(),
                withdrawal_without_financial_penalty=without.isoformat(), final_withdrawal=final.isoformat(),
                past_dates=[name for name, value in (("start", start), ("without_penalty", without),
                                                     ("final_withdrawal", final), ("end", end)) if value < today])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("code", help="Six-digit paper code")
    parser.add_argument("year", help="Four-digit offering year")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def meta():
        return provenance(url, "Massey University", licence=CREDIT)

    try:
        args = parser.parse_args(argv)
        if not re.fullmatch("[0-9]{6}", args.code) or not re.fullmatch("20[0-9]{2}", args.year):
            raise Invalid("Expected six-digit course code and four-digit year")
        year = int(args.year)
        url, modified = course_url(fetch(INDEX), args.code)
        title, items = read_page(fetch(url), args.code)
        today = datetime.now(ZoneInfo(ZONE)).date()
        rows, skipped, years = [], [], set()
        for pos, item in enumerate(items, 1):
            try:
                y = item["year"]
                if type(y) is not int or not 2000 <= y <= 2099:
                    raise ValueError("Unknown offering year")
                years.add(y)
                if y == year:
                    rows.append(dict(position=pos, **offering(item, today)))
            except (TypeError, KeyError, ValueError):
                label = [str(pos)]
                if isinstance(item, dict):
                    label.extend(item[k] for k in ("full_location", "semester_label") if isinstance(item.get(k), str))
                skipped.append(" | ".join(label))
        if not rows:
            if skipped:
                raise ValueError(f"No verified offering for {year}. Unreadable records {skipped}")
            raise Invalid(f"No offering listed for {year}. Published years {sorted(years)}")
        info = dict(meta(), code=args.code, title=title, year=year, index_url=INDEX, page_last_modified=modified,
                    timezone=ZONE, checked_on=today.isoformat(), listed_all_years=len(items),
                    listed_years=sorted(years), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, warning=NOTE)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Could not verify paper offerings. {exc}", meta())


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(m["code"], m["title"], m["year"], m["returned"], "of", m["listed_all_years"], "across all years")
        print(CREDIT, m["source_url"], "page modified", m["page_last_modified"] or "unknown",
              "retrieved", m["retrieved_at"])
        print(NOTE, ZONE, "as of", m["checked_on"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for r in doc["results"]:
            print(r["position"], r["location"], r["delivery_code"], r["semester"], sep=" | ")
            print("Administrative dates", r["administrative_start"], "to", r["administrative_end"],
                  "| Withdraw without financial penalty", r["withdrawal_without_financial_penalty"],
                  "| Final withdrawal", r["final_withdrawal"])
            if r["past_dates"]:
                print("Already past", ", ".join(r["past_dates"]))
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
