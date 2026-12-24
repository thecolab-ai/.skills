#!/usr/bin/env python3
"""Read Gisborne District Council public impound listings."""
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


def parse(page, now):
    require(page.rstrip().endswith("</html>") and page.count("<h1>Impounded Dogs</h1>") == 1)
    require(not re.search(r"""rel\s*=\s*['"]?next|paginat|class="pager|[?&]page=|load more|next page""", page, re.I))
    require(page.count("<table") == page.count("</table>") == 1)
    head, body = page.split("<tbody>")
    require([clean(c) for c in re.findall(r"<th>(.*?)</th>", head, re.S)] == HEADERS)
    body, tail = body.split("</tbody>")
    require("<tr" not in tail)
    record = re.compile(r"<tr>(.*?)</tr>", re.S)
    rows = record.findall(body)
    require(rows and not record.sub("", body).strip())
    results, seen = [], set()
    for row in rows:
        cells = re.findall(r"<td>(.*?)</td>", row, re.S)
        require(len(cells) == len(HEADERS) == row.count("<td") == row.count("</td>"))
        ident, when, _, breed, colour, sex, _, age, desexed = map(clean, cells)
        require(re.fullmatch(r"[0-9]+", ident) and ident not in seen and (breed or colour))
        require(sex in ("MALE", "FEMALE", ""))
        require(not any("\ufffd" in value for value in (breed, colour, age, desexed)))
        seen.add(ident)
        stamp = datetime.strptime(when.replace(".", "").upper(), "%Y-%m-%d AT %I:%M%p")
        require(stamp <= now.replace(tzinfo=None))
        results.append(dict(impound_id=ident, impounded_local=stamp.isoformat(timespec="minutes"),
                            breed=breed or None, colour=colour or None, sex=sex or None, age=age or None,
                            desexed=desexed or None))
    return results


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--breed", help="Part of the published breed")
    parser.add_argument("--colour", help="Part of the published colour")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        filters = {k: plain(v.strip()) for k, v in vars(args).items() if k != "json" and v is not None}
        if not all(filters.values()):
            raise InputError("Supply a nonblank breed or colour")
        page = nzfetch.fetch_text(URL, allowed_hosts={"onlineservices.gdc.govt.nz"},
                                  timeout=15, max_bytes=500_000)
        rows = parse(page, datetime.now(NZ))
        matches = [r for r in rows if all(value in plain(r[key] or "") for key, value in filters.items())]
        if not matches:
            raise InputError("No matching descriptions in the published register. Custody unknown.")
        latest = max(r["impounded_local"] for r in rows)
        meta = provenance(URL, OWNER, licence=RIGHTS, latest_data=latest)
        meta.update(total=len(rows), matched=len(matches), paging_complete=True, timezone="Pacific/Auckland", note=NOTE)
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
        return error_envelope(6, "Empty, changed or invalid register. Custody unknown.", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(RIGHTS, NOTE)
        print(f"{meta['matched']} of {meta['total']} rows · latest listed intake {meta['latest_data']} Pacific/Auckland")
        for row in data["results"]:
            print(row["impound_id"], row["impounded_local"],
                  *(f"{key} {row[key] or 'unknown'}" for key in ("breed", "colour", "sex", "age", "desexed")), sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
