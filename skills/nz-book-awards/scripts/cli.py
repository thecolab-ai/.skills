#!/usr/bin/env python3
"""Find New Zealand Book Awards archive entries by year or keyword."""
import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://nzbookawards.nz/"
OWNER = "New Zealand Book Awards Trust"
SERIES = {
    "adult": ("new-zealand-book-awards/past-winners", "1"),
    "children": ("new-zealand-book-awards-for-children-and-young-adults/past-winners", "2"),
}
NOTICE = ("Past Winners archive only. Keep the programme, prize and placing as published. "
          "Entries can include people and publications. Missing credits and publication details are unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def normalise(value):
    return " ".join(unicodedata.normalize("NFD", value.casefold()).replace("\u0304", "").replace("’", "'").split())


def content(page):
    # The year selector is populated by the embedded page data. Decode strings only.
    fragments = re.findall(r"self\.__next_f\.push\((\[1,.*?\])\)</script>", page)
    stream = "".join(json.loads(frag)[1] for frag in fragments)
    marker = '{"years":['
    if stream.count(marker) != 1 or "</html>" not in page or 'rel="next"' in page:
        raise ValueError("Missing or incomplete award archive")
    archive, _ = json.JSONDecoder().raw_decode(stream, stream.index(marker))
    buttons = [int(year) for year in re.findall(r"<button[^>]*>([0-9]{4})</button>", page)]
    if not buttons or buttons != archive["years"] or buttons != sorted(set(buttons), reverse=True):
        raise ValueError("Archive years disagree with the public year selector")
    return archive


def label(value, optional=False):
    if optional and value in (None, ""):
        return None
    if not isinstance(value, str) or not value.strip() or value.startswith("$") or "\ufffd" in value:
        raise ValueError("Invalid archive field")
    return value.strip()


def parse(page, series, year, query):
    slug, code = SERIES[series]
    archive = content(page)
    if (archive["slugCurrent"] != slug or archive["viewMode"] != "byYear"
            or archive["pageHeading"] != "Past Winners" or archive.get("next")):
        raise ValueError("Wrong award series or paged data")
    years = archive["years"]
    if max(years) > datetime.now(NZ).year:
        raise ValueError("Future award year")
    records, seen = [], set()
    for group in archive["allEventGroups"]:
        if group["category"]["code"] != code or not group["entries"]:
            raise ValueError("Wrong category or empty prize group")
        for entry in group["entries"]:
            identity = label(entry["_id"])
            if (identity in seen or entry["year"] != group["year"]
                    or any(group[k] != entry["event"][k] for k in ("year", "title", "_id"))):
                raise ValueError("Repeated entry or conflicting award year or event")
            seen.add(identity)
            publication = label(entry["publishYear"], True)
            if publication and not re.fullmatch(r"\d{4}", publication):
                raise ValueError("Invalid publication year")
            records.append(dict(award_year=group["year"], programme=label(group["title"]),
                                prize=label(entry["prizeTitle"]), entry=label(entry["bookTitle"]),
                                credits=label(entry["credits"], True), publisher=label(entry["publisher"], True),
                                publication_year=publication))
    if {r["award_year"] for r in records} != set(years):
        raise ValueError("Missing or extra award years")
    if year is None and not query:
        year = max(years)
    if year is not None and year not in years:
        raise InputError(f"Year absent from this archive. Listed years: {', '.join(map(str, years))}")
    rows = [r for r in records if (year is None or year == r["award_year"])
            and any(query in normalise(r[k] or "") for k in ("entry", "credits", "prize", "programme"))]
    if not rows:
        raise InputError("No matching prize, entry or credit in this archive")
    meta = provenance(ROOT + slug, OWNER, latest_data=str(max(r["award_year"] for r in rows)))
    meta.update(series=series, archive_years=years, archive_total=len(records), returned=len(rows),
                paging_complete=True, notice=NOTICE)
    return result_envelope(rows, meta)


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("series", choices=SERIES)
    parser.add_argument("--year", type=int, help="award year, distinct from publication year")
    parser.add_argument("--query", help="phrase in entry, credits, prize or programme across years")
    parser.add_argument("--json", action="store_true")
    url = ROOT + SERIES["adult"][0]
    try:
        opts = parser.parse_args(args)
        url = ROOT + SERIES[opts.series][0]
        query = normalise(opts.query or "")
        if opts.query is not None and not query:
            raise InputError("Supply a non-empty phrase")
        data, _, final = nzfetch.fetch_bytes(url, timeout=16, max_bytes=2_000_000,
                                              allowed_hosts={"nzbookawards.nz"}, expect_json=False)
        if final != url:
            raise ValueError("Archive moved")
        return parse(data.decode("utf-8"), opts.series, opts.year, query)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        return error_envelope(6, f"Invalid awards archive: {exc}", provenance(url, OWNER))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['archive_total']} entries in this archive | "
              f"latest listed award year {max(meta['archive_years'])}")
        print(meta["notice"])
        for r in data["results"]:
            print(f"{r['award_year']} | {r['programme']} | {r['prize']} | {r['entry']}")
            if r["credits"]:
                print(r["credits"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
