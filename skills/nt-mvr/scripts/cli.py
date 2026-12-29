#!/usr/bin/env python3
"""Read one NT Motor Vehicle Registry branch's published hours and closure list."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://nt.gov.au/driving/mvr"
OWNER = "Northern Territory Government"
LICENCE = "Copyright NT Government. See https://nt.gov.au/page/copyright-disclaimer-and-privacy"
ACST = timezone(timedelta(hours=9, minutes=30))
OFFICES = ("darwin", "casuarina", "palmerston", "alice-springs", "katherine",
           "tennant-creek", "nhulunbuy", "jabiru", "yulara")
NOTE = ("Published hours in Darwin ACST (UTC+09:30). Keep exclusions, notices and test hours separate. "
        "Some dates omit the year. No listed closures does not confirm opening. "
        "Live access, holiday changes and appointment availability unknown.")


# HTML rel is a space-separated list of link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:"(?:[^"]*\s)?next(?=\s|")|'(?:[^']*\s)?next(?=\s|')|next(?=[\s>]))""", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def office_slug(value):
    name = plain(value).removeprefix("mvr ")
    if name in ("casuarina (post shop)", "casuarina post shop"):
        return "casuarina"
    return name.replace(" ", "-")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def schedule(block):
    lines = [clean(p) for p in re.findall(r"<(?:p|li)>(.*?)</(?:p|li)>", block, re.S)]
    if not lines or not all(lines) or " ".join(lines) != clean(block):
        raise ValueError("Missing or incomplete schedule")
    return lines


def closures(page, skipped):
    table, = re.findall(r'id="closuresTable">(.*?)</div>', page, re.S)
    if table.count("<table ") != 1 or table.count("</table>") != 1:
        raise ValueError("Missing or changed closure table")
    headers = [clean(t) for t in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    if headers not in (["Date", "Status"], ["Date and time", "Status"]):
        raise ValueError("Changed closure headings")
    # Some branches omit the empty table body entirely.
    layout = re.fullmatch(r"\s*<h([23])\b[^>]*>Closures</h\1>\s*<table\b[^>]*>\s*"
                          r"<thead\b[^>]*>\s*<tr\b[^>]*>\s*"
                          r"<th\b[^>]*>\s*Date(?: and time)?\s*</th>\s*<th\b[^>]*>\s*Status\s*</th>\s*"
                          r"</tr>\s*</thead>\s*(?:<tbody>(.*?)</tbody>\s*)?</table>\s*", table, re.S)
    if not layout:
        raise ValueError("Incomplete closure table")
    body = layout[2]
    if not body or not body.strip():
        return None
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if (not records or len(records) + 1 != table.count("<tr") or len(records) + 1 != table.count("</tr>")
            or re.sub(r"<tr\b[^>]*>.*?</tr>", "", body, flags=re.S).strip()):
        raise ValueError("Incomplete closure table")
    rows = []
    for number, row in enumerate(records, 1):
        cells = [clean(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != 2 or not all(cells) or row.count("<td") != 2 or clean(row) != " ".join(cells):
            skipped.append(clean(row) or f"closure row {number}")
            continue
        rows.append(dict(when=cells[0], wording=cells[1]))
    if not rows:
        raise ValueError("No verifiable closure rows: " + ", ".join(skipped))
    return rows


def parse(page, office, now, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page or NEXT_LINK.search(page)
            or page.count('id="closuresTable"') != 1):
        raise ValueError("Missing or truncated MVR page")
    title, = re.findall(r'<h1\b[^>]*>(.*?)</h1>', page, re.S)
    expected = "MVR " + office.replace("-", " ").title()
    if office == "casuarina":
        expected += " (post shop)"
    if clean(title) != expected:
        raise ValueError("Wrong MVR branch")
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    if modified.utcoffset() != timedelta(hours=9, minutes=30) or modified > now:
        raise ValueError("Unexpected branch page timestamp")
    (opening, theory), = re.findall(r"<h2\b[^>]*>Opening hours</h2>(.*?)<h2>Theory test hours</h2>(.*?)</div>",
                                    page, re.S)
    hours, tests = schedule(opening), schedule(theory)
    if (not re.search(r"\d", hours[0]) or not re.search(r"\d|appointment", tests[0], re.I)
            or (hours[0].endswith(":") and len(hours) == 1)):
        raise ValueError("Check opening and theory test details")
    address, = re.findall(r"<h2>Contact</h2>\s*<p>(.*?)</p>", page, re.S)
    street = ", ".join(clean(x) for x in re.split(r"<br\s*/?>", address))
    if not re.search(r" NT 08\d\d$", street) or "PO Box" in street:
        raise ValueError("Missing street address")
    contact = re.split(r"</div>|<h[1-6]\b", page.split("<h2>Contact</h2>", 1)[1], maxsplit=1)[0]
    paragraphs = (clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", contact, re.S))
    phone = next((p for p in paragraphs if p.startswith("Phone:") and re.search(r"\d", p)), None)
    alerts = []
    for block in re.findall(r'<div class="[^"]*ntg-sidewide-alert[^"]*" role="alert">(.*?)</div>', page, re.S):
        links = re.findall(r'<a href="(https://nt\.gov\.au/[a-z0-9/-]+)"', block)
        if not clean(block) or len(links) != block.count("<a "):
            raise ValueError("Changed NT site alert")
        alerts.append(dict(text=clean(block), links=links))
    if len(alerts) != page.count('ntg-sidewide-alert ms-2"'):
        raise ValueError("Incomplete NT site alert")
    return stamp, dict(office=expected, address=street, opening_hours=hours, theory_test_hours=tests,
                       listed_closures=closures(page, skipped), site_alerts=alerts, phone_contact=phone)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, timeout=16, max_bytes=600000, allowed_hosts={"nt.gov.au"})
    if final.split("#", 1)[0].rstrip("/") != url:
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("office", choices=OFFICES, type=office_slug)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        url += "/mvr-" + args.office
        page = fetch_page(url)
        now = datetime.now(ACST)
        skipped = []
        stamp, row = parse(page, args.office, now, skipped)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp, retrieved_at=now.isoformat())
        meta.update(latest_data_kind="branch page modification", returned=1, total=1,
                    closure_rows=len(row["listed_closures"] or []), paging_complete=True, note=NOTE)
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped),
                        warning=f"Skipped {len(skipped)} incomplete closure rows: " + ", ".join(skipped))
        if not row["listed_closures"]:
            meta["note"] += " Closures: None listed. Exceptions unknown."
        return result_envelope([row], meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError as exc:
        code = 2 if isinstance(exc, InputError) else 6
        return error_envelope(code, str(exc) if code == 2 else f"Check MVR branch page: {exc}",
                              provenance(url, OWNER, licence=LICENCE))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta, row = data["meta"], data["results"][0]
        print(f"{row['office']} · {row['address']}")
        print(meta["note"])
        if row["phone_contact"]:
            print(row["phone_contact"])
        if meta.get("warning"):
            print(meta["warning"])
        for notice in row["site_alerts"]:
            print(notice["text"], *notice["links"])
        print("Listed closure rows", meta["closure_rows"])
        for entry in row["listed_closures"] or []:
            print(entry["when"], entry["wording"])
        print("Opening hours", *row["opening_hours"], sep="\n  ")
        print("Theory test hours", *row["theory_test_hours"], sep="\n  ")
        print(f"{OWNER} · {meta['source_url']} · modified {meta['latest_data']} · retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
