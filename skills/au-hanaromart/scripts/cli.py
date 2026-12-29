#!/usr/bin/env python3
"""Read Hanaromart's Australian store directory and flag ambiguous hours."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

OWNER = "Hanaromart"
HOST = "www.hanaromartonline.com"
URL = "https://" + HOST + "/hanaromart-shop"
DAYS = "Mon Tue Wed Thu Fri Sat Sun".split()
TIME = r"(?:1[0-2]|[1-9])(?::[0-5]\d)?[ap]m"
ZONES = {"QLD": "Australia/Brisbane", "NSW": "Australia/Sydney", "VIC": "Australia/Melbourne"}
STATES = {"queensland": "QLD", "new south wales": "NSW", "victoria": "VIC"}
NOTE = ("Undated directory only. Times are local to the store. Freshness and holiday hours unknown. "
        "Do not infer hours for missing, reversed or overlapping days. Some addresses are incomplete.")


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


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=2000000)
    target = urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != HOST or target.query
            or target.path.removesuffix("/") != urlsplit(url).path.removesuffix("/")):
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8", "replace")


def issues(hours):
    # Preserve the source wording. Never choose between competing time windows.
    parts = re.split(fr"{TIME}\s*-\s*{TIME}", hours, flags=re.I)
    if len(parts) < 2 or parts[-1].strip():
        raise ValueError("Missing or unexpected trading times")
    days = []
    for group in parts[:-1]:
        for label in group.strip(" /").split("/"):
            names = [d.strip().title().replace("Thur", "Thu") for d in label.split("-")]
            if len(names) > 2 or any(d not in DAYS for d in names):
                raise ValueError("Unrecognised day group")
            start, end = DAYS.index(names[0]), DAYS.index(names[-1])
            if end < start:
                return ["Reversed day range. Days covered are unclear."]
            days.extend(DAYS[start:end + 1])
    warnings = []
    for kind, selection in (("Missing", [d for d in DAYS if d not in days]),
                            ("Overlapping", [d for d in DAYS if days.count(d) > 1])):
        if selection:
            warnings.append(kind + " days: " + ", ".join(selection))
    return warnings


def card(fields):
    if any("\ufffd" in field for field in fields):
        raise ValueError("Unreadable store text")
    if fields.count("Trading Hours") != 1 or fields.index("Trading Hours") not in (2, 3):
        raise ValueError("Missing name, address or hours")
    split = fields.index("Trading Hours")
    name, address = fields[0], " ".join(fields[1:split])
    hours = " ".join(fields[split + 1:])
    if re.search(r"[0-9]", name) or not re.search(r"[0-9]", address):
        raise ValueError("Unexpected store name or address")
    warnings = issues(hours)
    state, postcode = None, None
    match = re.search(r"\b(QLD|NSW|VIC) (\d{4})$", address)
    if match:
        state, postcode = match.groups()
    elif match := re.match(r"(\d{4}) Queensland\b", address):
        state, postcode = "QLD", match[1]
    else:
        warnings.append("State and postcode not verified.")
    if "knox" in name.casefold() and "oakleigh" in address.casefold():
        address, postcode = None, None
        warnings.append("Knox listing contains an Oakleigh address. Address and postcode withheld.")
    return dict(store=name, state=state, address=address, postcode=postcode, timezone=ZONES.get(state),
                trading_hours=hours, warnings=warnings)


def parse(page, skipped=None):
    page = visible_html(page)
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or re.search(
            r"""rel\s*=\s*['"]next|[?&]page=|Load More|Show More|maintenance|unavailable|unable to load""",
            page, re.I)):
        raise ValueError("Missing or paginated store directory")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    prefix, *blocks = re.split(r'<div role="listitem"[^>]*>', main)
    if (not blocks and re.fullmatch(r"\s*<h1\b[^>]*>\s*HANAROMART STORES\s*</h1>\s*", main)
            and not re.search(r"Trading Hours|wixui-repeater__item|\ufffd", page)):
        return []
    if (not re.search(r"<h([13])\b[^>]*>\s*HANAROMART STORES\s*</h\1>", main)
            or not blocks or "Trading Hours" in prefix or "wixui-repeater__item" in prefix
            or main.count("wixui-repeater__item") > len(blocks)):
        raise ValueError("Incomplete store directory")
    rows = []
    seen = set()
    for pos, block in enumerate(blocks, 1):
        fields = [" ".join(html.unescape(s).replace("\u200b", "").split()) for s in re.split("<[^>]+>", block)]
        fields = [s for s in fields if s]
        try:
            if block.count("wixui-repeater__item") != 1:
                raise ValueError("Missing or repeated store card marker")
            row = card(fields)
            key = plain(row["store"])
            if key in seen:
                raise ValueError("Repeated store name")
            seen.add(key)
            rows.append(row)
        except ValueError as exc:
            name = fields[0] if fields and not re.search(r"\d", fields[0]) else None
            skipped.append(dict(card=pos, store=name, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable store cards")
    return rows


def matches(row, query):
    if query.isdecimal():
        return query == row["postcode"]
    state = STATES.get(query, query.upper())
    if state in ZONES:
        return row["state"] == state
    text = plain(row["store"] + " " + (row["address"] or ""))
    return query in text or re.sub(r"\bmount\b", "mt", query) in text


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", type=str.strip, help="name or address fragment, state or exact postcode")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="Copyright, no open licence identified")
    try:
        args = parser.parse_args(argv)
        q = plain(args.query)
        if (args.query is not None and not q) or (q.isdecimal() and not re.fullmatch("[0-9]{4}", q)):
            raise Invalid("Enter a name, suburb or four-digit postcode")
        skipped = []
        rows = parse(fetch(URL), skipped)
        meta.update(total=len(rows) + len(skipped), paging_complete=True, hours_date=None, warning=NOTE,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    retrieved_at=provenance(URL, OWNER)["retrieved_at"])
        if not rows:
            meta.update(partial=True, paging_complete=False, returned=0,
                        warning="No stores listed. Directory completeness and trading hours unknown. " + NOTE)
            if q:
                raise ValueError("No visible cards to verify the search")
            return result_envelope([], meta)
        if skipped:
            details = ", ".join(f"#{s['card']} {s['store'] or 'unknown'} ({s['reason']})" for s in skipped)
            meta["warning"] = f"Partial directory. Skipped {len(skipped)} ({details}). " + NOTE
        if q:
            rows = [r for r in rows if matches(r, q)]
        if not rows:
            if skipped:
                raise ValueError("Cannot rule out matches in skipped cards. " + meta["warning"])
            raise Invalid("No matching directory card. Some addresses lack postcodes.")
        meta["returned"] = len(rows)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify directory: {exc}", meta)


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total"], meta["warning"])
        for row in data["results"]:
            print(row["store"], row["address"] or "Address unknown", sep=" | ")
            print(" ", row["timezone"] or "Local", row["trading_hours"])
            for warning in row["warnings"]:
                print("  Warning:", warning)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
