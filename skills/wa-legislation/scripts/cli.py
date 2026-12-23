#!/usr/bin/env python3
"""Read the Western Australian Legislation register of in-force and ceased Acts."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.legislation.wa.gov.au/legislation/statutes.nsf/"
OWNER = "Parliamentary Counsel’s Office, Western Australia"
TERMS = "© State of Western Australia, CC BY 4.0 with exceptions"
AWST = timezone(timedelta(hours=8))
SCOPE = ("Register labels only. Historical coverage varies. Version dates do not "
         "establish commencement or the law applicable on a particular date.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def act_url(identifier):
    return f"{ROOT}law_{identifier}.html&view=consolidated"


def records(text, table):
    if ("</html>" not in text or "\ufffd" in text or re.search(r"rel=['\"]next['\"]", text)
            or text.count(f"<table class='{table}'>") != 1):
        raise ValueError("Incomplete or unexpected register page")
    content = text.split(f"<table class='{table}'>")[1].partition("</table>")
    if not content[1] or content[0].count("<tbody>") != 1 or not content[0].endswith("</tbody>"):
        raise ValueError("Incomplete register table")
    header, body = content[0][:-8].split("<tbody>")
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not rows or "".join("<tr>" + row + "</tr>" for row in rows) != body:
        raise ValueError("No rows or malformed register table")
    return header, rows


def parse_index(text, letter):
    header, rows = records(text, "ifnif")
    if (f"<title>WALW - Acts in force and ceased - {letter}</title>" not in text
            or "<th>Title</th><th>Act No</th>" not in header):
        raise ValueError("Wrong register letter or changed columns")
    results = []
    for row in rows:
        match = re.match(r"<td><a href='law_(a[0-9]+)\.html&amp;view=consolidated' "
                         r"class='(citation|title|alias) (alive|ceased)'>([^<]+)</a></td><td>([^<]+)</td>", row)
        if not match or not clean(match[4]) or not clean(match[5]):
            raise ValueError("Changed Act link, title, number or register label")
        identifier, kind, label, title, number = match.groups()
        year = re.search(r"\b[12]\d{3}\b", number)
        results.append(dict(title=clean(title), title_type=kind, act_number=clean(number),
                            act_year=year[0] if year else None, identifier=identifier,
                            listing="in force" if label == "alive" else "ceased", url=act_url(identifier)))
    return results


def parse_date(value):
    return datetime.strptime(clean(value), "%d %b %Y").date().isoformat()


def parse_act(text, identifier):
    if f"href='law_{identifier}.atom'" not in text:
        raise ValueError("Requested Act ID absent from register page")
    header, rows = records(text, "consolidated")
    if (len(rows) != 1 or "<th>Consolidated Version</th>" not in header or
            "<th>Currency start" not in header or "<th>Currency end" not in header or "<th>Suffix</th>" not in header):
        raise ValueError("Expected one consolidated version with currency dates")
    detail = re.search(r"<th>Act No:</th><td>([^<]+)</td><th>Assent Date:</th><td>([^<]+)</td>", text)
    match = re.match(r"<td>([^<]+)</td><td>([^<]+)</td><td class='([a-z]+)'>([^<]+)</td><td>([^<]+)</td>", rows[0])
    if not detail or not match or not all(clean(value) for value in (*detail.groups(), *match.groups())):
        raise ValueError("Missing or unexpected Act details or version dates")
    title, start, style, end, suffix = match.groups()
    if (style, end) not in (("current", "Current"), ("repealed", "Repealed"), ("expired", "Expired")):
        raise ValueError("Unrecognised currency end label")
    pdf = re.findall(r"href='(RedirectURL\?OpenAgent&amp;query=mrdoc_[0-9]+\.pdf)'", rows[0])
    if len(pdf) != 1:
        raise ValueError("Missing or changed version PDF link")
    return dict(title=clean(title), identifier=identifier, act_number=clean(detail[1]),
                assent_date=parse_date(detail[2]), currency_start=parse_date(start),
                currency_end=end, suffix=clean(suffix), url=act_url(identifier), pdf_url=ROOT + html.unescape(pdf[0]))


def run(argv):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search")
    search.add_argument("prefix", help="beginning of Act title, at least two characters")
    lookup = sub.add_parser("lookup")
    lookup.add_argument("identifier", help="Act ID from search, e.g. a693")
    for command in (search, lookup):
        command.add_argument("--json", action="store_true")
    url = ROOT + "actsall.html"
    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            prefix = clean(args.prefix).casefold()
            if len(prefix) < 2 or prefix[0] not in "abcdefghijklmnopqrstuvwyz":
                raise InputError("Supply at least two characters starting with a listed letter (A–W, Y, Z)")
            url = ROOT + f"actsall_{prefix[0]}.html"
        else:
            if not re.fullmatch(r"a[0-9]{1,9}", args.identifier):
                raise InputError("Use an Act ID from search, e.g. a693")
            url = act_url(args.identifier)
        text = nzfetch.fetch_text(url, allowed_hosts={"www.legislation.wa.gov.au"}, timeout=15, max_bytes=2_000_000)
        today = datetime.now(AWST).date()
        warnings = []
        latest = None
        if args.command == "search":
            index = parse_index(text, prefix[0].upper())
            results = [r for r in index if r["title"].casefold().startswith(prefix)]
            total = len(index)
            if not results:
                warnings.append("No matching prefix in this letter index. Try another spelling or the full title.")
        else:
            row = parse_act(text, args.identifier)
            latest = row["currency_start"]
            if max(latest, row["assent_date"]) > today.isoformat():
                warnings.append("Register dates include a future date. Verify the linked record before use.")
            results = [row]
            total = 1
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))

    meta = provenance(url, OWNER, licence=TERMS, latest_data=latest)
    meta.update(total=total, matched=len(results), paging_complete=True, scope=SCOPE,
                attribution=f"Based on content from the Western Australian Legislation website at {today:%d %B %Y}. "
                "For the latest information on Western Australian legislation, visit www.legislation.wa.gov.au.")
    if warnings:
        meta["warnings"] = warnings
    return result_envelope(results, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['matched']} of {meta['total']} entries. {SCOPE}")
        for warning in meta.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(f"{row['title']} | {row['act_number']} | {row['identifier']}")
            if "listing" in row:
                print(row["listing"], row["title_type"])
            else:
                print(f"Assent {row['assent_date']} | version {row['suffix']} | "
                      f"currency {row['currency_start']} to {row['currency_end']}")
                print(row["pdf_url"])
            print(row["url"])
        print(f"{TERMS} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(meta["attribution"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
