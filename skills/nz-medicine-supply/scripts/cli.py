#!/usr/bin/env python3
"""Read Pharmac's New Zealand medicine supply notice index."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.pharmac.govt.nz"
BASE = "https://www.pharmac.govt.nz"
PATH = "/medicine-funding-and-supply/medicine-notices"
INDEX = BASE + PATH
OWNER = "Pharmac | Te Pātaka Whaioranga"
LICENCE = "© Pharmac CC BY 4.0 with exceptions. Filtered index, no endorsement. https://www.pharmac.govt.nz/about-this-site/copyright"
NOTE = "Undated index. NZ update dates may be old. Inclusion or absence cannot establish current supply or availability."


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


def positive(value):
    if type(value) is not int or value < 1:
        raise ValueError("Invalid count or identifier")
    return value


def index(page):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    if re.search(r"""<(?:link|a)\b[^>]*\brel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Unexpected pagination in medicine index")
    raw, = re.findall(r'id="medicineIndexApp" data-appData="([^"]+)"', page)
    info = json.loads(html.unescape(raw))
    if "</html>" not in page or "�" in page:
        raise ValueError("Incomplete index")
    return info, BASE + "/api/medicineindex/data/" + str(positive(info["Root"]))


def parse(info, data, today):
    total = info["TotalCount"]
    items = data["Items"]
    if (type(total) is not int or total < 0 or type(data["Total"]) is not int or data["Total"] != total
            or type(data["Pages"]) is not int or data["Pages"] != 1
            or not isinstance(items, list) or len(items) != total or not isinstance(info["TypeList"], list)):
        raise ValueError("Unexpected paging or incomplete listing")
    if not total and (set(info) != {"Root", "TypeList", "TotalCount"} or set(data) != {"Items", "Total", "Pages"}):
        raise ValueError("Unverified empty medicine index")
    counts = {}
    for entry in info["TypeList"]:
        name, count = entry["Title"], entry["Count"]
        if not name.strip() or name in counts or type(count) is not int or count < 0:
            raise ValueError("Invalid type list")
        counts[name] = count
    # Do not choose between conflicting records for the same notice.
    ids = Counter(i["ID"] for i in items if isinstance(i, dict) and type(i.get("ID")) is int)
    links = Counter(i["Link"] for i in items if isinstance(i, dict) and isinstance(i.get("Link"), str))
    rows, skipped = [], []
    observed = Counter()
    known_on_invalid = Counter()
    unknown_tags = 0
    for pos, item in enumerate(items, 1):
        label = f"row {pos}"
        if isinstance(item, dict) and isinstance(item.get("Title"), str):
            label += " " + item["Title"].strip()
        entries = item.get("Type") if isinstance(item, dict) else None
        if not isinstance(entries, list):
            entries = []
        tags = [t["Title"] for t in entries if isinstance(t, dict)
                and isinstance(t.get("Title"), str) and t["Title"] in counts]
        if not tags or len(set(tags)) != len(entries):
            known_on_invalid.update(set(tags))
            skipped.append(f"{label}: invalid notice types")
            unknown_tags += 1
            continue
        observed.update(tags)
        try:
            number = positive(item["ID"])
            title, link = item["Title"].strip(), item["Link"]
            updated = datetime.strptime(item["LastUpdatedDate"], "%d %b %Y").date()
            if (not title or "�" in title or item["Status"] != "" or updated > today
                    or not re.fullmatch(PATH + r"/[a-z0-9-]+", link)):
                raise ValueError
        except (KeyError, ValueError, TypeError, AttributeError):
            skipped.append(f"{label}: invalid notice details")
            continue
        if ids[number] > 1 or links[link] > 1:
            skipped.append(f"{label}: duplicate notice")
            continue
        rows.append(dict(title=title, types=tags, updated=updated.isoformat(), url=BASE + link))
    # Each unreadable type list could contribute at most one of each tag.
    if any(not known_on_invalid[tag] <= count - observed[tag] <= unknown_tags for tag, count in counts.items()):
        raise ValueError("Notice type counts disagree")
    return rows, counts, skipped


def title_text(value):
    return re.sub(r"(?<=\d) *(mcg|mg|g|ml)\b", r" \1", plain(value))


def matches_title(query, title):
    needle = title_text(query)
    if re.match(r"\d+(?:\.\d+)? (mcg|mg|g|ml)\b", needle):
        # Exclude tails of decimals, grouped numbers and fractions.
        return re.search(r"(?<![\d.])(?<!\d[,/⁄])" + re.escape(needle), title_text(title)) is not None
    # Preserve literal substrings, including partially typed compact units.
    return plain(query) in plain(title) or needle in title_text(title)


def fetch(url, *, api=False):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=15, max_bytes=1000000 if api else 2000000,
        accept="application/json,*/*" if api else "*/*", expect_json=api)
    if final.partition("#")[0].removesuffix("/") != url:
        raise ValueError("Unexpected medicine index redirect")
    return raw.decode("utf-8")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--title", help="substring of notice title")
    parser.add_argument("--type", help="published notice type")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        for value in (args.title, args.type):
            if value is not None and not plain(value):
                raise Invalid("Supply non-empty filters")
        info, url = index(fetch(url))
        data = json.loads(fetch(url, api=True))
        if any(part.get("error") or part.get("next") or part.get("hasMore")
               for part in (info, data, data["Data"])):
            raise ValueError("Incomplete medicine index")
        if not info["TotalCount"] and set(data) != {"Data"}:
            raise ValueError("Unrecognised empty medicine response")
        rows, counts, skipped = parse(info, data["Data"], datetime.now(NZ).date())
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(index_url=INDEX, total=info["TotalCount"], type_counts=counts, paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), notice=NOTE)
        if args.type:
            target = plain(args.type)
            if target not in {plain(t) for t in counts}:
                raise Invalid("Unknown type. Choose from " + ", ".join(counts))
            rows = [r for r in rows if target in {plain(t) for t in r["types"]}]
        if args.title:
            rows = [r for r in rows if matches_title(args.title, r["title"])]
        meta["returned"] = len(rows)
        if not rows and skipped:
            return error_envelope(6, "No verified match in partial medicine index. Supply unknown.", meta)
        if not rows and info["TotalCount"]:
            raise Invalid("No matching notices in default listing. Supply unknown.")
        if rows:
            meta["latest_data"] = max(r["updated"] for r in rows)
        else:
            meta["notice"] = "No notices listed. Medicine supply unknown. " + NOTE
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify medicine index ({exc})", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "|", meta["returned"], "of", meta["total"], "notices")
        print("Index counts (overlapping):", ", ".join(f"{k} {v}" for k, v in meta["type_counts"].items()))
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        print(meta["notice"])
        for row in data["results"]:
            print(row["updated"], row["title"], ", ".join(row["types"]), row["url"], sep=" | ")
        print(INDEX, "retrieved", meta["retrieved_at"])
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
