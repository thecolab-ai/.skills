#!/usr/bin/env python3
"""Read Tauranga and Horowhenua council beach mobility equipment notices."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

COUNCILS = {"tauranga": "Tauranga City Council", "horowhenua": "Horowhenua District Council"}
URLS = {
    "tauranga": "https://www.tauranga.govt.nz/culture-and-community/strengthening-community/accessibility/beach-wheelchairs",
    "horowhenua": "https://www.horowhenua.govt.nz/CommunityPlaces/Community-Services/Health-Disability/All-Terrain-Mobility-Aids",
    "mats": "https://www.tauranga.govt.nz/culture-and-community/strengthening-community/accessibility/beach-access-mats",
}
NOTE = ("Selected undated council notices. Current availability, installation, "
        "equipment suitability and any updates since publication unknown. "
        "A location or booking link does not confirm availability.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(ok):
    if not ok:
        raise ValueError("Unexpected council listing")


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def blocks(page, end, layout):
    require(page.count("</html>") == 1 and "\ufffd" not in page)
    require(not re.search(r"""rel\s*=\s*["']?next\b|[?&]page=|load more""", page, re.I))
    body = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", "", page, flags=re.S | re.I)
    body = body[body.rfind("<h1"):]
    require(body.count(end) == 1)
    raw = body.split(end)[0]
    parts = [(tag, text(value)) for tag, value in re.findall(r"<(h[1-3]|p|li)\b[^>]*>(.*?)</\1>", raw, re.S)
             if text(value)]
    require(" ".join(tag for tag, _ in parts) == layout)
    lines = [line for _, line in parts]
    require(text(raw) == " ".join(lines))
    return lines


def check_skipped(lines):
    require(not re.search(r"availab|suspend|clos(ed|ure)|repair|withdraw|book|temporar|hire|removed",
                          " ".join(lines), re.I))


def equipment(page, council):
    if council == "horowhenua":
        lines = blocks(page, "<h2><strong>How to use the mobility aids", "h1 p p p p p h2 p p")
        require(lines[0] == "All Terrain Mobility Aids" and "hire" in lines[1])
        require("wheelchairs" in lines[2] and "rollators" in lines[2] and lines[6] == "How to book")
        require("Levin Aquatic Centre" in lines[7] and lines[8] == "Book an all terrain mobility aid")
        check_skipped(lines[3:6])
        return [dict(section=lines[0], text=lines[1:3]), dict(section=lines[6], text=[lines[7]])]
    lines = blocks(page, "Was this information helpful?", "h1 h2 p p p p h3 p p")
    require(lines[0] == "Beach wheelchairs" and "wheelchairs" in lines[1] and "wheelchairs" in lines[2])
    require(lines[6] == "Other accessible beach equipment" and "beach buggy" in lines[8])
    return [dict(section=lines[1], text=lines[2:6]), dict(section=lines[6], text=lines[7:])]


def mat_sites(page):
    lines = blocks(page, "<h3>Accessible beach facilities and equipment", "h1 h2 p p p li li li li")
    require(lines[0] == "Beach access mats" and "Current locations include" in lines[4])
    require(len(set(lines[5:])) == 4)
    check_skipped(lines[1:4])
    return dict(section=lines[0], text=[lines[4]], locations=lines[5:])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=COUNCILS)
    parser.add_argument("--json", action="store_true")
    council = source = "tauranga"

    def info(key):
        owner = COUNCILS[council]
        return provenance(URLS[key], owner, licence=f"© {owner}. Personal non-commercial use.")

    def fetch(key):
        url = URLS[key]
        return nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=500_000)

    try:
        council = source = parser.parse_args(argv).council
        rows = equipment(fetch(council), council)
        meta = info(council)
        for row in rows:
            row.update(source_url=URLS[council], retrieved_at=meta["retrieved_at"])
        if council == "tauranga":
            source = "mats"
            mats = mat_sites(fetch(source))
            mats.update(source_url=URLS[source], retrieved_at=info(source)["retrieved_at"])
            rows.append(mats)
        meta.update(total=len(rows), latest_data=None, paging_complete=True, partial=True, note=NOTE)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), info(source))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info(source), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Missing or changed council equipment page. Availability unknown.", info(source))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["licence"], meta["total"], "sections")
        print(NOTE)
        for row in data["results"]:
            print(row["section"])
            print(*row["text"], *row.get("locations", []), sep="\n")
            print(row["source_url"], "retrieved", row["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
