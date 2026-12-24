#!/usr/bin/env python3
"""Read the parking section on one Wellington region hospital page."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


OWNER = "Health New Zealand | Te Whatu Ora"
BASE = "https://www.healthnz.govt.nz/hospitals-services/hospitals/wellington-hutt-and-kapiti/"
HOSPITALS = {
    "wellington": "Wellington Regional Hospital",
    "kenepuru": "Kenepuru Community Hospital",
    "hutt": "Hutt Hospital",
}
HEADINGS = {
    "wellington": ["Parking", "Mobility parking", "Parking fees", "Car parking for cancer patients"],
    "kenepuru": ["Parking"],
    "hutt": ["Parking information", "Parking fees"],
}
LICENCE = ("© Health New Zealand | Te Whatu Ora, adapted under CC BY 4.0 "
           "(https://creativecommons.org/licenses/by/4.0/). Grouped text, spacing normalised.")
WARNING = ("Undated parking information. Current charges and space availability unknown. "
           "Amounts in NZD. Linked maps excluded.")


def url_for(key):
    return BASE + HOSPITALS[key].lower().replace(" ", "-")


def parse(page, key):
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    page = " ".join(page.split())
    if (page.count("</html>") != 1 or re.search(r"""rel=['"]next['"]|[?&]page=\d""", page, re.I)
            or re.findall("<title>(.*?)</title>", page) != [HOSPITALS[key]] or "\ufffd" in page):
        raise ValueError("Unexpected or incomplete hospital page")
    heading = HEADINGS[key][0]
    block, = re.findall(r'<h2\b[^>]*> <span [^>]+>' + heading + r'</span><br/> </h2>(.*?)(?=<h2\b)', page)
    rows = [dict(heading=heading, paragraphs=[])]
    parts = re.findall(r"<(p|h3|li)\b[^>]*>(.*?)</\1>", block)
    if len(parts) != len(re.findall(r"<(?:p|h3|li)\b", block)) or len(parts) != len(re.findall(r"</(?:p|h3|li)>", block)):
        raise ValueError("Incomplete paragraphs")
    text = [clean(fragment) for _, fragment in parts]
    if clean(block) != " ".join(text):
        raise ValueError("Unrecognised parking content")
    for (tag, _), value in zip(parts, text):
        if tag == "h3":
            rows.append(dict(heading=value, paragraphs=[]))
        elif not re.fullmatch(r"Wellington Regional Hospital map with parking information|"
                              r"Hutt Hospital parking map PDF [\d.]+ [KM]B", value):
            rows[-1]["paragraphs"].append(value)
    if [r["heading"] for r in rows] != HEADINGS[key] or any(not r["paragraphs"] for r in rows):
        raise ValueError("Missing or changed parking section")
    groups = {r["heading"]: " ".join(r["paragraphs"]) for r in rows}
    if key == "kenepuru":
        if groups["Parking"] != "There is a car park at the hospital. Parking is free.":
            raise ValueError("Check Kenepuru free parking terms")
    else:
        fees = groups["Parking fees"]
        if (not re.search(r"Parking is free for the first \d+ minutes\.", fees)
                or len(re.findall(r"\$\d+(?:\.\d\d)?(?= )", fees)) != 2 or clean(block).count("$") != 2):
            raise ValueError("Changed fee text")
        if key == "hutt" and ("continuous hours" not in fees or "or more hours" not in fees):
            raise ValueError("Missing Hutt duration conditions")
        if key == "wellington" and ("weekdays" not in fees or "weekends" not in fees
                                    or len(rows[1]["paragraphs"]) < 5 or len(rows[-1]["paragraphs"]) < 2):
            raise ValueError("Incomplete Wellington terms")
    meta = provenance(url_for(key), OWNER, licence=LICENCE)
    meta.update(latest_data=None, total=len(rows), returned=len(rows), paging_complete=True,
                warning=WARNING, timezone="Pacific/Auckland", hospital=HOSPITALS[key])
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("hospital", choices=HOSPITALS)
    parser.add_argument("--json", action="store_true")
    url, owner = url_for("wellington"), OWNER
    try:
        args = parser.parse_args(argv)
        url = url_for(args.hospital)
        page = nzfetch.fetch_text(url, allowed_hosts={"www.healthnz.govt.nz"}, timeout=14, max_bytes=1500000)
        data = parse(page, args.hospital)
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify hospital parking: {exc}"
        if code == 4:
            message += ". The site can refuse cloud servers. Try a home connection."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, owner),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(meta["licence"], url, "retrieved", meta["retrieved_at"])
        print(meta["hospital"], "Pacific/Auckland |", meta["warning"])
        print(meta["returned"], "of", meta["total"])
        for row in data["results"]:
            print(row["heading"])
            for p in row["paragraphs"]:
                print("-", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
