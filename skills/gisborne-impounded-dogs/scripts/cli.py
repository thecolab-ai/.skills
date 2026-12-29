#!/usr/bin/env python3
"""Read Gisborne District Council public impound listings."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

URL = "https://onlineservices.gdc.govt.nz/general-content/service?serviceName=ImpoundedDogsList&viewer=c9f35116-4b38-4d0a-960c-a9d99724ed70"
OWNER = "Gisborne District Council"
RIGHTS = "© Gisborne District Council. Non-commercial personal or internal business use only."
HEADERS = ["Impound ID", "When", "Name", "Breed", "Colour", "Sex", "Microchip", "Age", "Desexed"]
NOTE = ("Published entries only. Times assumed local to Gisborne. Register revision time, completeness "
        "and current custody unknown. An absent entry cannot rule out impoundment. "
        "Impound IDs distinguish otherwise similar listings.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def require(ok):
    if not ok:
        raise ValueError("Unexpected impound register")


def description(field, value):
    if field == "colour":
        value = re.sub(r"[/&]|\band\b", " ", value)
    elif field == "breed":
        value = re.sub(r"\bx\b", "cross", value.replace("/", " "))
    return " ".join(value.split())


def matches_description(field, query, text):
    value = plain(text)
    alternate = description(field, query)
    # A separator by itself can only match its literal spelling.
    return query in value or (bool(alternate) and alternate in description(field, value))


def parse(page, now):
    require(page.rstrip().endswith("</html>") and page.count("<h1>Impounded Dogs</h1>") == 1)
    require(not re.search(r"""rel\s*=\s*['"]?next|paginat|class="pager|[?&]page=|load more|next page""", page, re.I))
    require(page.count("<table") == page.count("</table>") == 1)
    head, body = page.split("<tbody>")
    require([clean(c) for c in re.findall(r"<th>(.*?)</th>", head, re.S)] == HEADERS)
    body, tail = body.split("</tbody>")
    require("<tr" not in tail and tail.lstrip().startswith("</table>") and head.rstrip().endswith("</thead>"))
    record = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S)
    rows = record.findall(body)
    require(not record.sub("", body).strip() and len(rows) == body.count("<tr") == body.count("</tr>"))
    if not rows:
        require(not re.search(r"unavailable|unable to load|maintenance|\berror\b|try again|failed", clean(page), re.I))
    # Count the first cell even on malformed rows, without treating any later
    # numeric field as the impound ID.
    ids = []
    for row in rows:
        first = re.match(r"\s*<td\b[^>]*>(.*?)</td>", row, re.S)
        ids.append(clean(first[1]) if first else "")
    counts = Counter(ids)
    results, skipped = [], []
    for pos, (row, ident) in enumerate(zip(rows, ids), 1):
        cells = re.findall(r"<td>(.*?)</td>", row, re.S)
        valid_id = re.fullmatch(r"[0-9]+", ident)
        try:
            require(len(cells) == len(HEADERS) == row.count("<td") == row.count("</td>"))
            _, when, _, breed, colour, sex, _, age, desexed = map(clean, cells)
            require(valid_id and counts[ident] == 1 and (breed or colour))
            require(sex in ("MALE", "FEMALE", ""))
            require(not any("\ufffd" in value for value in (breed, colour, age, desexed)))
            stamp = datetime.strptime(when.replace(".", "").upper(), "%Y-%m-%d AT %I:%M%p")
            require(stamp <= now.replace(tzinfo=None))
        except ValueError:
            skipped.append(f"row {pos}" + (f" (ID {ident})" if valid_id else ""))
            continue
        results.append(dict(impound_id=ident, impounded_local=stamp.isoformat(timespec="minutes"),
                            breed=breed or None, colour=colour or None, sex=sex or None, age=age or None,
                            desexed=desexed or None))
    return results, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--breed", help="Part of the published breed")
    parser.add_argument("--colour", help="Part of the published colour")
    parser.add_argument("--sex", type=str.upper, choices=("MALE", "FEMALE"))
    parser.add_argument("--impound-id", help="Exact numeric impound ID")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        filters = {k: plain(v) for k, v in (("breed", args.breed), ("colour", args.colour)) if v is not None}
        if not all(filters.values()):
            raise InputError("Supply a nonblank breed or colour")
        if args.impound_id is not None and not re.fullmatch("[0-9]+", args.impound_id):
            raise InputError("Supply a numeric impound ID")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"onlineservices.gdc.govt.nz"},
                                            timeout=15, max_bytes=500_000)
        expected, actual = urlsplit(URL), urlsplit(final)
        if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
                or actual.path.removesuffix("/") != expected.path.removesuffix("/")
                or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
            raise ValueError("Redirect changed the requested resource or parameters")
        page = raw.decode("utf-8")
        rows, skipped = parse(page, datetime.now(NZ))
        matches = [r for r in rows if (not args.sex or args.sex == r["sex"])
                   and (not args.impound_id or args.impound_id == r["impound_id"])
                   and all(matches_description(key, value, r[key]) for key, value in filters.items())]
        latest = max((r["impounded_local"] for r in rows), default=None)
        meta = provenance(URL, OWNER, licence=RIGHTS, latest_data=latest)
        meta.update(total=len(rows) + len(skipped), matched=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    timezone="Pacific/Auckland", note=NOTE)
        if skipped and not matches:
            return error_envelope(6, "No verified match in incomplete register. Custody unknown.", meta)
        if rows and not matches:
            raise InputError("No matching descriptions in the published register. Custody unknown.")
        if not rows:
            meta["note"] = "No dogs listed. " + NOTE
        return result_envelope(matches, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        if isinstance(exc, nzfetch.RateLimited):
            return error_envelope(4, "Network error: register rate limited. Stop and wait.",
                                  provenance(URL, OWNER), retry_after=exc.retry_after)
        if isinstance(exc, nzfetch.Blocked):
            return error_envelope(4, "Network error: register blocked. Try a home connection.",
                                  provenance(URL, OWNER), retry_after=exc.retry_after)
        return error_envelope(5, f"Network error: {exc}", provenance(URL, OWNER))
    except ValueError:
        return error_envelope(6, "Changed or invalid register. Custody unknown.", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
        return data.get("error", {}).get("code", 0)
    if meta.get("partial"):
        print("Partial register. Skipped", meta["skipped_count"], *meta["skipped"],
              file=sys.stderr if "error" in data else sys.stdout)
    if "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(RIGHTS, meta["note"])
        print(f"{meta['matched']} of {meta['total']} rows · latest verified intake {meta.get('latest_data', 'unknown')} Pacific/Auckland")
        for row in data["results"]:
            print(row["impound_id"], row["impounded_local"],
                  *(f"{key} {row[key] or 'unknown'}" for key in ("breed", "colour", "sex", "age", "desexed")), sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
