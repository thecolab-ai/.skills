#!/usr/bin/env python3
"""Read annual Queensland household electricity and reticulated gas rebates."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.qld.gov.au/community/cost-of-living-support/concessions/energy-concessions/electricity-gas-rebates"
OWNER = "Queensland Government"
LICENCE = "© The State of Queensland 2026. CC BY 4.0 with exceptions."
AEST = timezone(timedelta(hours=10))
NOTE = ("Published annual rebates only. Read the joint eligibility section including electricity-only "
        "qualifications. No eligibility assessment or confirmation of payment.")
LABELS = ("Electricity Rebate", "Reticulated Natural Gas Rebate")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def today():
    return datetime.now(AEST).date()


def text(markup):
    plain = html.unescape(re.sub(r"<[^>]*>", " ", markup))
    return re.sub(r" +([.*])", r"\1", " ".join(plain.split()))


def parse(page, current):
    if "</html>" not in page or "\ufffd" in page or re.search(r'rel=["\x27]next', page, re.I):
        raise ValueError("Incomplete or paginated page")
    stamp, = re.findall(r'<meta name="DCTERMS.modified" content="([^"]+)"', page)
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    main = re.sub(r"<!--.*?-->|<(script|svg|style)\b.*?</\1>", "", main, flags=re.S)
    dates, = re.findall(r"Last updated: ([0-9]+ [A-Za-z]+ [0-9]{4}) Last reviewed:", text(main))
    modified = datetime.strptime(dates, "%d %B %Y").date()
    if stamp != modified.isoformat() or not 0 <= (current - modified).days <= 366:
        raise ValueError("Stale, future or conflicting update dates")
    (heading, intro, section), = re.findall(
        r"<h1\b[^>]*>(.*?)</h1>(.*?)<h2\b[^>]*>Eligibility</h2>(.*?)<h2\b[^>]*>How to apply</h2>", main, re.S)
    if text(heading) != "Electricity and gas rebates":
        raise ValueError("Wrong Queensland page")
    rate_list, _ = re.findall(r"<ul\b[^>]*>(.*?)</ul>", intro, re.S)
    if intro.count("$") != 2 or rate_list.count("<li") != 2:
        raise ValueError("Changed rebate list")
    rates = []
    for label, item in zip(LABELS, re.findall(r"<li\b[^>]*>(.*?)</li>", rate_list, re.S), strict=True):
        match = re.fullmatch(rf"the {label}—\$([0-9]+\.[0-9]{{2}}) per year \(GST inclusive\)\.?", text(item))
        if not match:
            raise ValueError("Unexpected amount, period or GST basis")
        rates.append(dict(rebate=label, annual_aud=match[1], gst="inclusive"))
    gst, = re.findall(r"(Please note, all rebates are GST inclusive\..+?on bills\.)", text(intro))
    if "GST exclusive" not in gst:
        raise ValueError("Changed GST billing note")
    terms = text(re.sub(r"<li\b[^>]*>", " • ", section))
    terms = terms.replace(".* This includes", ". \n* This includes")
    if (section.count("<li") != 5 or section.count("</li>") != 5 or terms.count("(Electricity Rebate only)") != 2
            or not all(key in terms for key in ("Foster Child Health Care Card", "Commonwealth Seniors Health Card",
                        "not eligible for the electricity rebate", "Queensland Seniors Card", "Pensioner Concession Card",
                        "Services Australia Health Care Card", "Veteran Gold Card", "Asylum seeker status",
                        "Low Income Health Care Card", "Ex-Carer Allowance", "principal place of residence",
                        "only one rebate per household", "metered consumption"))):
        raise ValueError("Changed or incomplete eligibility section")
    return stamp, rates, gst, terms


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    url = URL

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, OWNER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"qld-energy-rebates: {message} ({url})", file=sys.stderr)
        return code

    try:
        parser.parse_args(argv)
        page = nzfetch.fetch_text(url, timeout=15, max_bytes=600_000, allowed_hosts={"www.qld.gov.au"})
        stamp, rows, gst, terms = parse(page, today())
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, IndexError) as exc:
        return fail(6, f"Cannot verify Queensland rebate page: {exc}")
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(total=len(rows), returned=len(rows), paging_complete=True, timezone="Queensland AEST (UTC+10)",
                note=NOTE, billing_note=gst, eligibility_text=terms)
    if "--json" in argv:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"Queensland energy rebates | updated {stamp} | {len(rows)} annual rates")
        for r in rows:
            print(f"{r['rebate']} | AUD {r['annual_aud']} per year including GST")
        print(gst, NOTE, terms, LICENCE, f"Retrieved {meta['retrieved_at']} from {url}", sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
