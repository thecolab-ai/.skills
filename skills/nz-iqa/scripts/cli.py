#!/usr/bin/env python3
"""Read the NZQA IQA wait notice or January 2027 fee announcement."""
import argparse
import html
import json
from datetime import datetime
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www2.nzqa.govt.nz"
WAIT = "https://www2.nzqa.govt.nz/international/recognise-overseas-qual/apply-iqa/"
FEES = "https://www2.nzqa.govt.nz/about-us/news/iqa-maintenance-fee-changes/"
OWNER = "New Zealand Qualifications Authority"
LICENCE = "© NZQA, CC BY 4.0 with exceptions. Apply for commercial permission. https://www2.nzqa.govt.nz/about-this-site/copyright/"
SERVICES = ("International Qualification Assessment (IQA)", "Pre-1998 qualification fee",
            "Skill Shortage List Assessment add-on", "Teaching Assessment add-on(s)",
            "Post Evaluation Review", "Appeal", "Fees for an Overseas Study Assessment (OSA)")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def fees(page):
    published, = re.findall(r'<div class="page-hero__publish-date">(.*?)</div>', page, re.S)
    date = datetime.strptime(clean(published), "%d %B %Y").date().isoformat()
    raw, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if ("From 1 January 2027, the following fee structure applies" not in clean(page)
            or date > "2027-01-01" or page.count("<tr") != len(SERVICES) + 1):
        raise ValueError("Unexpected fee schedule")
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", raw, re.S)
    cells = [[clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", b, re.S)] for b in blocks]
    if cells[0] != ["Fees", "GST inclusive"]:
        raise ValueError("Missing tax heading")
    rows = []
    for index, (service, (description, price)) in enumerate(zip(SERVICES, cells[1:], strict=True)):
        extra = index in (1, 2, 3)
        match = re.fullmatch(r"\$([1-9][0-9]*)( \(in addition to the IQA fee above\))?", price)
        if (not description.startswith(service + " ") or not match or bool(match[2]) != extra
                or (index == 1 and "waived" not in description)):
            raise ValueError("Unexpected service, fee or conditions")
        rows.append(dict(service=service, description=description, nzd=int(match[1]), printed_fee=price))
    return rows, dict(latest_data=date, effective_from="2027-01-01", currency="NZD",
                      notice="NZQA announcement from 1 January 2027 NZ time. GST inclusive. Later changes unknown.")


def wait(page):
    section, = re.findall(r"How long it takes to evaluate applications</h2>(.*?)</ul>", page, re.S)
    text = clean(section.replace("<li>", " • "))
    if ("average wait" not in text or "IQA applications" not in text or ("verification" not in text
            and "verifying" not in text) or not re.search(r"\b[1-9]\d* weeks?\b", text)):
        raise ValueError("Unrecognised IQA wait notice")
    return [dict(wait_notice=text)], dict(notice="Undated average only. Individual wait unknown.")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("lookup", choices=["wait", "fees-2027"])
    parser.add_argument("--json", action="store_true")
    url = WAIT
    try:
        args = parser.parse_args(argv)
        if args.lookup == "fees-2027":
            url = FEES
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=500000)
        if "</html>" not in page or "�" in page or 'rel="next"' in page:
            raise ValueError("Incomplete page")
        rows, fields = (fees if url == FEES else wait)(page)
        banners = [clean(json.loads(html.unescape(b))["content"]) for b in
                   re.findall(r'data-element="sitebanner" data-props="([^"]+)"', page)]
        if len(banners) != page.count('data-element="sitebanner"') or not all(banners):
            raise ValueError("Unreadable announcement")
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(**fields, alerts=banners, total=len(rows), returned=len(rows), paging_complete=True)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        return error_envelope(6, f"Could not verify IQA information ({exc})", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "|", meta["total"], "returned, complete", "|", meta["notice"])
        if "latest_data" in meta:
            print("Published", meta["latest_data"])
        for alert in meta["alerts"]:
            print(alert)
        for row in data["results"]:
            if "wait_notice" in row:
                print(row["wait_notice"])
            else:
                print(row["description"], "| NZD", row["printed_fee"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
