#!/usr/bin/env python3
"""Read category-level yearly pay estimates from public Tahatū pages."""
import html
import argparse
from datetime import datetime
import json
import math
from pathlib import Path
from urllib.parse import unquote, urlsplit
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

HOST = "tahatu.govt.nz"
ROOT = "https://" + HOST
INDEX = ROOT + "/work/explore-career-ideas"
OWNER = "Tertiary Education Commission"
CREDIT = ("Tertiary Education Commission via Tahatū Career Navigator (https://tahatu.govt.nz), "
          "CC BY 4.0. Fields selected and reformatted by TheColab. TEC has not approved, "
          "endorsed or tested the changes and is not accountable for errors.")
NOTE = ("Page publication date only. Estimate date and freshness unknown. "
        "Career information only, unsuitable for setting or negotiating pay or visa applications.")
SLUG = r"[0-9]{3}-[a-z0-9]+(?:-[a-z0-9]+)*"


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


def required(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Invalid title or identifier")
    return value.strip()


def directory(data, page, skipped):
    items = {}
    bad = {}
    damaged_slugs = set()
    if not isinstance(data["majorWorkCategories"], list):
        raise ValueError("Invalid major categories")
    for group in data["majorWorkCategories"]:
        if not isinstance(group["minorClassifications"], list):
            raise ValueError("Invalid minor categories")
        for pos, item in enumerate(group["minorClassifications"], 1):
            try:
                code = required(item["code"])
                url = required(item["url"])
                slug = url.removeprefix(INDEX + "/")
                if not re.fullmatch(SLUG, slug) or url != INDEX + "/" + slug or code != slug[:3]:
                    raise ValueError("Unexpected category link")
                entry = dict(category=required(item["nameEnglish"]), slug=slug, url=url)
            except (KeyError, TypeError, ValueError):
                fields = item if isinstance(item, dict) else {}
                path = str(fields.get("url", "")).removeprefix(INDEX + "/")
                code = fields.get("code")
                if re.fullmatch(SLUG, path):
                    damaged_slugs.add(path)
                    code = path[:3]
                label = fields.get("nameEnglish") or code or f"category {pos}"
                bad[str(code or label)] = dict(position=pos, title=str(label))
                continue
            if items.setdefault(code, entry) != entry:
                raise ValueError("Inconsistent category links")
    skipped.extend(item for code, item in bad.items() if code not in items)
    links = set(re.findall(r"""href=['"]""" + re.escape(INDEX) + '/(' + SLUG + r""")['"]""", page))
    valid = {r["slug"] for r in items.values()}
    known = links | damaged_slugs
    if len({slug[:3] for slug in known}) != len(known):
        raise ValueError("Conflicting category links")
    if not valid <= links or any(slug[:3] not in bad for slug in links - valid):
        raise ValueError("Incomplete category directory")
    return sorted(items.values(), key=lambda r: r["category"])


def pay_range(rates, frequency):
    pay, = [r for r in rates if isinstance(r, dict) and r.get("frequency") == frequency]
    low, high = pay["midLowerBound"], pay["midUpperBound"]
    if not all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in (low, high)) or low > high:
        raise ValueError("Unavailable or invalid pay range")
    return dict(most_common_low_nzd=low, most_common_high_nzd=high)


def occupation(row):
    title = required(row["titleEnglish"])
    maori = required(row["titleMaori"]) if row.get("titleMaori") else None
    code = required(row["code"])
    url = required(row["url"])
    if not re.fullmatch(r"[A-Z][0-9]+", code) or not re.fullmatch(
            re.escape(INDEX + "/occupation/" + code) + r"-[^/?#\s]+", url):
        raise ValueError("Unknown occupation link")
    rates = row["remunerations"]
    entry = dict(code=code, title=title, title_maori=maori, url=url, **pay_range(rates, "Yearly"))
    for frequency in ("Hourly", "Weekly"):
        try:
            entry[frequency.lower()] = pay_range(rates, frequency)
        except (ValueError, KeyError, TypeError, OverflowError):
            entry[frequency.lower()] = None
    return entry


def alternate_match(job, term):
    titles = job.get("alternateTitles")
    if isinstance(titles, list):
        for item in titles:
            if isinstance(item, dict) and isinstance(item.get("content"), str):
                for title in item["content"].split(","):
                    if term in plain(title):
                        return title.strip()
    return None


def parse(page, url, query=""):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page or re.search(r"""rel\s*=\s*['"]next""", page, re.I):
        raise ValueError("Incomplete or paginated page")
    blob, = re.findall(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    page = re.sub(r"<script\b.*?</script>", "", page, flags=re.S | re.I)
    props = json.loads(blob)["props"]["pageProps"]
    data = props["tecApiData"]
    stamp = datetime.strptime(props["pageData"]["publishDate"], "%d %b %Y").date()
    if props["key"] != url.removeprefix(ROOT + "/") or stamp > datetime.now(NZ).date():
        raise ValueError("Wrong page or future publication")
    meta = provenance(url, OWNER, licence="CC BY 4.0 (TEC content)", latest_data=stamp.isoformat())
    skipped = []
    if url == INDEX:
        rows = directory(data, page, skipped)
        total = len(rows) + len(skipped)
    else:
        if data["url"] != url or data["code"] != url.split("/")[-1][:3]:
            raise Invalid("Unknown category. Copy the slug from categories.")
        jobs = data["occupations"]
        counts = re.findall(r"Showing career ideas ([01])-(\d+) of (\d+)", page)
        visible = set(re.findall(r"""href=['"]""" + re.escape(INDEX) + r"""/occupation/([^'"]+)['"]""", page))
        if not isinstance(jobs, list) or len(counts) != page.count("Showing career ideas"):
            raise ValueError("Cannot reconcile occupation count")
        total = len(jobs)
        if not total:
            if (counts != [("0", "0", "0")] or visible
                    or re.search(r"unavailable|unable to load|/occupation/", page, re.I)):
                raise ValueError("Cannot verify an empty Tahatū category")
        elif counts:
            # Only the first group of titles may be visible before Show all.
            (first, last, listed), = counts
            if first != "1" or not 1 <= int(last) <= total or int(listed) != total:
                raise ValueError("Cannot reconcile occupation count")
        elif len(visible) != total:
            raise ValueError("Cannot reconcile occupation links")
        rows, alternatives, seen = [], [], set()
        term = plain(query)
        skipped_title = False
        for i, job in enumerate(jobs, 1):
            names = [job.get(k) for k in ("titleEnglish", "titleMaori", "titlePluralEnglish", "titlePluralMaori")
                     if isinstance(job, dict) and isinstance(job.get(k), str)]
            primary = not term or any(term in plain(t) for t in names)
            try:
                entry = occupation(job)
                if entry["code"] in seen:
                    raise ValueError("Duplicate occupation")
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                skipped_title |= primary
                skipped.append(dict(position=i, title=next((t for t in names if t.strip()), f"occupation {i}")))
                continue
            seen.add(entry["code"])
            if primary:
                rows.append(entry)
            elif alias := alternate_match(job, term):
                alternatives.append(dict(entry, matched_alternate_title=alias))
        # A broader occupation can list a more specific job as an alias.
        if not rows and not skipped_title:
            rows = alternatives
        meta.update(category=required(data["nameEnglish"]), currency="NZD", period="yearly",
                    basis="before tax", estimate_date=None, warning=NOTE)
    meta.update(total=total, returned=len(rows), paging_complete=True, partial=bool(skipped),
                skipped=skipped, skipped_count=len(skipped), attribution=CREDIT)
    if not total:
        if url == INDEX:
            raise ValueError("Cannot verify an empty Tahatū directory")
        meta["warning"] += " No occupations listed. Pay unknown."
        return result_envelope([], meta)
    if not rows:
        if url == INDEX:
            return error_envelope(6, "No readable career categories.", meta)
        if skipped:
            return error_envelope(6, "Unable to verify a matching pay range. Some records were skipped.", meta)
        return error_envelope(2, "No matching occupation in this category.", meta)
    return result_envelope(rows, meta)


def read_page(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=18, max_bytes=4000000,
                                        expect_json=False)
    target = urlsplit(final)
    path = unquote(target.path).removesuffix("/")
    if (target.scheme != "https" or target.hostname != HOST or target.port not in (None, 443)
            or target.query or path != urlsplit(url).path.removesuffix("/")):
        raise ValueError("Redirect changed the career category")
    return raw.decode("utf-8")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    cats = sub.add_parser("categories")
    pay = sub.add_parser("pay", allow_abbrev=False)
    pay.add_argument("slug")
    pay.add_argument("--find", help="Title fragment, falling back to alternate titles")
    for p in (cats, pay):
        p.add_argument("--json", action="store_true")
    url = INDEX
    query = ""
    try:
        args = parser.parse_args(argv)
        if args.action == "pay":
            query = (args.find or "").strip()
            if not re.fullmatch(SLUG, args.slug) or (args.find is not None and not plain(query)):
                raise Invalid("Use the slug from categories and nonblank search text")
            url += "/" + args.slug
        page = read_page(url)
        return parse(page, url, query)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = f"network error: {exc}"
        if code == 4:
            message += ". Try a home connection in New Zealand."
        if exc.status == 404 and not exc.limited and url != INDEX:
            code, message = 2, "Category not found. Copy the slug from categories."
        return error_envelope(code, message, provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify Tahatū page: {exc}", provenance(url, OWNER))


def main(argv):
    result = run(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
        if "total" in m:
            print(m["source_url"], "page published", m["latest_data"], "retrieved", m["retrieved_at"],
                  file=sys.stderr)
        if m.get("partial"):
            print("Skipped", m["skipped_count"], m["skipped"], file=sys.stderr)
    else:
        print(m["attribution"])
        print(m["source_url"], "page published", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "matches of", m["total"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        if "category" in m:
            print(m["category"], "· Most common annual NZD before tax.", m["warning"])
            for r in result["results"]:
                if "matched_alternate_title" in r:
                    print("Alternate title:", r["matched_alternate_title"])
                print(r["title"], r["title_maori"] or "", r["most_common_low_nzd"], "to",
                      r["most_common_high_nzd"], r["url"])
                for key in ("hourly", "weekly"):
                    if rate := r[key]:
                        print(" ", key, "NZD before tax", rate["most_common_low_nzd"], "to", rate["most_common_high_nzd"])
        else:
            for r in result["results"]:
                print(r["slug"], r["category"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
