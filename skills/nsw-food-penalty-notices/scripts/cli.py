#!/usr/bin/env python3
"""Read NSW Food Authority penalty notices."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.foodauthority.nsw.gov.au"
PATH = "/offences/penalty-notices"
URL = "https://" + HOST + PATH
OWNER = "NSW Food Authority"
LICENCE = ("Includes material © State of New South Wales through the NSW Food Authority, "
           "sourced from NSW Food Authority, www.foodauthority.nsw.gov.au.")
NOTE = ("Alleged offences only. A notice does not establish a conviction or current conditions. "
        "Payment is not an admission of liability for related civil proceedings. "
        "Entries can change and ownership may differ.")
PAGE_SIZE = 50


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fetch(url):
    data, _, final = nzfetch.fetch_bytes(url, timeout=10, allowed_hosts=[HOST], max_bytes=1_000_000,
                                         headers={"Cache-Control": "no-cache"})
    target = urlsplit(final)
    expected = urlsplit(url)
    query = parse_qsl(target.query, keep_blank_values=True)
    if (target._replace(query="", fragment="").geturl().rstrip("/") != expected._replace(query="").geturl()
            or query != parse_qsl(expected.query)):
        raise ValueError("Unexpected register redirect")
    return data.decode("utf-8")


def day(text):
    return datetime.strptime(text, "%d %B %Y").date()


def visible_html(page):
    return re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)


def register_summary(page):
    summaries = re.findall(r'Last update: ([^<]+)<br /><strong>([0-9,]+)</strong> penalty notices', page)
    if len(summaries) != 1:
        raise ValueError("Missing or unexpected register summary")
    stamp, count = summaries[0]
    return day(stamp), int(count.replace(",", ""))


def parse_page(page, index, today):
    page = visible_html(page)
    updated, total = register_summary(page)
    current = re.findall(r'href="\?page=(\d+)" title="Current page"', page)
    if current != [str(index)] or "</html>" not in page:
        raise ValueError("Missing or unexpected register page")
    if (today - updated).days < -1:
        raise ValueError("Future register update: " + updated.isoformat())
    filters = re.findall(r"""<input\b[^>]*\sname\s*=\s*["']s["'][^>]*>""", page, re.I)
    filtered = any(not re.search(r"""\svalue\s*=\s*(?:""|'')""", tag, re.I) for tag in filters)
    if total == 0 or 'class="view-empty"' in page or filtered:
        raise ValueError("Cannot verify the unfiltered register")
    if (index + 1) * PAGE_SIZE >= total and (
            re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)
            or any(int(n) > index for n in re.findall(r'href="\?page=(\d+)"', page))):
        raise ValueError("Register pager conflicts with the published total")
    rows, skipped = [], []
    for tr in re.findall(r"<tr\b[^>]*>.*?</tr>", page, re.S):
        if "<td" not in tr:
            continue
        cells = re.findall(r'<td headers="view-field-penalty-notice-([a-z]+)-table-column[^>]*>(.*?)</td>', tr, re.S)
        number = next((clean(v) for k, v in cells if k == "number"), "")
        identifier = number if number.isdecimal() else f"row {index * PAGE_SIZE + len(rows) + len(skipped) + 1}"
        if ([k for k, _ in cells] != ["number", "trade", "city", "council", "date", "surname"]
                or tr.count("<td") != 6 or not number.isdecimal()
                or f'href="{PATH}/{number}"' not in cells[0][1]
                or re.search(r"<(?:s|strike|del)\b|line-through", tr, re.I)):
            skipped.append(identifier)
            continue
        _, trade, suburb, council, date, _ = [clean(v) for _, v in cells]
        try:
            alleged = day(date)
            if alleged > updated:
                raise ValueError
        except ValueError:
            skipped.append(identifier)
            continue
        rows.append(dict(number=number, trade_name=trade or None, suburb=suburb or None,
                         council=council or None, alleged_offence_date=alleged.isoformat(),
                         url=URL + "/" + number))
    if not rows or len(rows) + len(skipped) != min(PAGE_SIZE, total - PAGE_SIZE * index):
        raise ValueError("Incomplete register page")
    return updated.isoformat(), total, rows, skipped


def search(args):
    term = plain(args.query)
    council = plain(args.council)
    if ((not term and not council) or (args.query is not None and not term)
            or (args.council is not None and not council) or not 1 <= args.pages <= 25):
        raise Invalid("Enter a trade name, suburb or --council and use 1–25 pages")
    rows, skipped = [], []
    today = datetime.now(timezone.utc).date()
    # The bare URL can serve an older snapshot than the numbered pager links.
    for index in range(args.pages):
        page_url = f"{URL}?page={index}"
        page = fetch(page_url)
        # Check the update date before validating rows. The previous edition
        # may not have had this many pages.
        if index and register_summary(visible_html(page))[0].isoformat() < snapshot[0]:
            page = fetch(page_url)
        stamp, total, batch, bad = parse_page(page, index, today)
        if index and (stamp, total) != snapshot:
            raise ValueError("Register changed while paging")
        skipped.extend(bad)
        snapshot = stamp, total
        rows.extend(batch)
        scanned = len(rows) + len(skipped)
        if scanned == total:
            break
    numbers = [r["number"] for r in rows] + [n for n in skipped if n.isdecimal()]
    if len(set(numbers)) != len(numbers):
        raise ValueError("Repeated notices while paging")
    matches = [r for r in rows if council in plain(r["council"])
               and any(term in plain(r[k]) for k in ("trade_name", "suburb"))]
    meta = provenance(URL + "?page=0", OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(total=total, scanned=scanned, pages_read=index+1, paging_complete=len(rows) == total,
                matches=len(matches), scope=NOTE)
    if (today - datetime.fromisoformat(stamp).date()).days > 28:
        meta["scope"] += " Register update over 28 days old. Current inclusion unknown."
    if skipped:
        meta.update(skipped_count=len(skipped), skipped=skipped)
        meta["scope"] += f" Skipped {len(skipped)} unverifiable notices: " + ", ".join(skipped)
        if not matches:
            return error_envelope(6, "Search incomplete. " + meta["scope"], meta)
    if not matches and scanned < total:
        return error_envelope(6, "Search incomplete. Unscanned register pages may contain matches.", meta)
    if not matches:
        meta["warning"] = "No matching notices in the scanned register. Other records unknown."
    return result_envelope(matches, meta)


def detail(page, number):
    page = visible_html(page)
    fields = re.findall(r'field--name-field-penalty-notice-([a-z-]+) [^>]+>\s*'
                        r'<div class="field__label">.*?</div>\s*<div class="field__item">(.*?)</div>',
                        page, re.S)
    if any(re.search(r"<(?:s|strike|del)\b|line-through", value, re.I) for _, value in fields):
        raise ValueError("Withdrawn notice details")
    values = {k: clean(v) for k, v in fields}
    required = ("number", "trade", "city", "date", "code", "description", "nature", "amount",
                "issued-date", "issued-by")
    if set(values) - set(required) - {"street", "zip", "council", "surname", "name"}:
        raise ValueError("Unexpected notice fields. Check the original for updates.")
    if (len(values) != len(fields) or values.get("number") != number or "</html>" not in page
            or not all(values.get(key) for key in required)):
        raise ValueError("Missing or inconsistent notice details")
    amount = values["amount"]
    if not re.fullmatch(r"\$[0-9]+\.[0-9]{2}", amount):
        raise ValueError("Unexpected penalty amount")
    alleged, served = day(values["date"]), day(values["issued-date"])
    if alleged > served or served > datetime.now(timezone.utc).date() + timedelta(days=1):
        raise ValueError("Unexpected notice dates")
    return dict(number=number, trade_name=values["trade"], suburb=values["city"],
                council=values.get("council"), alleged_offence_date=alleged.isoformat(),
                offence_code=values["code"], allegation=values["description"],
                circumstances=values["nature"], penalty_aud=amount[1:],
                served=served.isoformat(), issued_by=values["issued-by"])


def run(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    listing = commands.add_parser("search", help="Filter recent pages by trading name, suburb or council")
    listing.add_argument("query", nargs="?")
    listing.add_argument("--council", help="Filter by council name, alone or with a search term")
    listing.add_argument("--pages", type=int, default=1, help="Scan 1–25 pages from the start")
    notice = commands.add_parser("notice", help="Read one published notice")
    notice.add_argument("number")
    for command in (listing, notice):
        command.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.action == "search":
            return search(args)
        if not re.fullmatch("[0-9]{1,15}", args.number):
            raise Invalid("Use the number from a search result")
        url += "/" + args.number
        row = detail(fetch(url), args.number)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=row["served"])
        meta.update(total=1, paging_complete=True, scope=NOTE + " Current register inclusion unknown.")
        return result_envelope([row], meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER, licence=LICENCE))
    except nzfetch.FetchError as exc:
        if args.action == "notice" and exc.status == 404 and not exc.limited:
            return error_envelope(2, "Notice not found (HTTP 404)", provenance(url, OWNER))
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER, licence=LICENCE))


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], meta["source_url"], file=sys.stderr)
    else:
        print(LICENCE, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(meta["scope"])
        if "scanned" in meta:
            print("Updated {latest_data} • {matches} matches in {scanned} of {total} notices".format(**meta))
        if "warning" in meta:
            print(meta["warning"])
        for row in result["results"]:
            print()
            for key, value in row.items():
                print(key.replace("_", " ").capitalize(), "•", value or "unknown")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
