#!/usr/bin/env python3
"""Read Modspace transportable home prices and stated exclusions."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Site Scope Ltd t/a Modspace"
HOST = "modspace.nz"
BASE = f"https://{HOST}/pricing/"
LICENCE = "© Site Scope Ltd t/a Modspace. All rights reserved."
NOTE = ("NZD including GST for the finished home only. Undated page. Price currency, "
        "availability and site costs unknown. Additional cost range is general guidance only.")
SIZES = {1: {30, 38, 43, 50}, 2: {38, 43, 50, 60, 70}}
ENTRY = re.compile(
    r'<a href="(/homes/(\d+)-bedroom-(\d+)m2/)"><span class="nm">([^<]+)</span>'
    r'<span class="sp">(\d+\.\d+) × (\d+\.\d+)m( · double width)?</span>'
    r'<span class="pr">\$([1-9]\d{0,2}(?:,\d{3})+)<small>incl\. GST</small></span></a>'
)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def parse(page):
    if (not page.rstrip().endswith("</html>") or "\ufffd" in page or
            "<h1>Transportable home prices</h1>" not in page or
            "finished home, including GST" not in page or
            re.search(r'[?&]page=|Load more', page, re.I)):
        raise ValueError("Missing or incomplete pricing page.")
    empty_page.no_next_page(page)
    section, = re.findall(r'<h2>Our homes and prices</h2>(.*?)</section>', page, re.S)
    groups = re.findall(r"<h3>(\d+) bedroom</h3>\s*<ul>(.*?)</ul>", section, re.S)
    if [int(g[0]) for g in groups] != list(SIZES):
        raise ValueError("Changed bedroom categories.")
    rows = []
    for group, source in groups:
        sizes = set()
        for item in re.findall(r"<li>(.*?)</li>", source, re.S):
            match = ENTRY.fullmatch(html.unescape(item))
            if not match:
                raise ValueError("Unrecognised home, dimension, price or GST label.")
            path, beds, area, name, length, width, extra, price = match.groups()
            if (beds != group or name != f"{beds}-Bed Home {area}m²" or int(area) in sizes
                    or min(float(length), float(width)) <= 0):
                raise ValueError("Inconsistent or repeated model.")
            sizes.add(int(area))
            rows.append(dict(name=name, bedrooms=int(beds), floor_area_sqm=int(area),
                             dimensions_m=f"{length} × {width}", width_note=extra and "double width",
                             home_nzd_incl_gst=int(price.replace(",", "")), url=f"https://{HOST}{path}"))
        if sizes != SIZES[int(group)]:
            raise ValueError("Missing or changed home sizes.")
    if not len(rows) == page.count('class="pr"') == section.count("<li") == section.count("</li>"):
        raise ValueError("Incomplete home list.")
    block, = re.findall(r"<h2>What’s not in the price</h2>(.*?)</section>", page, re.S)
    items = [html.unescape(v).strip() for v in re.findall(r"<li>([^<]+)</li>", block)]
    estimate, = re.findall(r"<p[^>]*>(On a turn-key job[^<]*)</p>", block)
    estimate = " ".join(html.unescape(estimate).split())
    if (len(set(items)) != 8 or block.count("<li") != 8 or not all(items) or
            not re.search(r"\$\d+k – \$\d+k", estimate) or "typical site" not in estimate
            or "complex sites cost more" not in estimate):
        raise ValueError("Changed exclusions or missing cost qualifications.")
    return rows, items, estimate


def run(argv):
    meta = provenance(BASE, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--beds", type=int, choices=SIZES)
        parser.add_argument("--sqm", type=int, choices=sorted(set.union(*SIZES.values())))
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.beds and args.sqm and args.sqm not in SIZES[args.beds]:
            raise Invalid("No such combination in the supported size list.")
        page = nzfetch.fetch_text(BASE, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
        rows, items, estimate = parse(page)
        selected = [r for r in rows if (not args.beds or r["bedrooms"] == args.beds)
                    and (not args.sqm or r["floor_area_sqm"] == args.sqm)]
        meta = provenance(BASE, OWNER, licence=LICENCE)
        meta.update(note=NOTE, excluded=items, additional_cost_note=estimate, total=len(rows),
                    returned=len(selected), paging_complete=True)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify Modspace prices: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        print(LICENCE, BASE)
        print("{returned}/{total} on one page | retrieved {retrieved_at}".format(**out["meta"]))
        print(NOTE)
        for row in out["results"]:
            print(row["name"], row["dimensions_m"], "m", row["width_note"] or "",
                  "NZD", row["home_nzd_incl_gst"], row["url"])
        print("Excluded", *out["meta"]["excluded"], out["meta"]["additional_cost_note"], sep="\n")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
