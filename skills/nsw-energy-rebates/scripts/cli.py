#!/usr/bin/env python3
"""Read the amount, customer categories and main conditions on a NSW energy rebate page."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

BASE = "https://www.energy.nsw.gov.au/households/grants-rebates"
OWNER = "NSW Department of Climate Change, Energy, the Environment and Water"
LICENCE = "CC BY 4.0 with exceptions. © " + OWNER + ". For current information go to energy.nsw.gov.au."
PROGRAMS = {
    "family": ("family-energy", "Family Energy Rebate", 4),
    "seniors": ("seniors-energy", "Seniors Energy Rebate", 2),
    "gas": ("nsw-gas", "NSW Gas Rebate", 7),
    "low-income": ("low-income-household", "Low Income Household Rebate", 6),
    "medical": ("medical-energy", "Medical Energy Rebate", 8),
    "life-support": ("life-support", "Life Support Rebate", 2),
}
NOTE = ("Amounts in AUD. Main sections only. Eligibility, current availability and other conditions "
        "unverified. Application dates apply only to the customer groups named.")
MONEY = r"\$[0-9]+(?:\.[0-9]{2})?"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def today():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def text(markup):
    plain = html.unescape(re.sub("<[^>]+>", " ", markup))
    return re.sub(r" +([.,])", r"\1", " ".join(plain.split()))


def check_amount(program, amount):
    if program == "seniors":
        pattern = rf"Customers receive {MONEY} each financial year\."
    elif program == "life-support":
        pattern = (r"Retail customers receive a rebate amount depending on the equipment type used\. "
                   r"Embedded network customers receive a rebate amount depending on the equipment type used\.")
    else:
        pattern = (rf"Retail customers receive up to {MONEY} each financial year\. "
                   rf"Embedded network customers receive (?:up to )?{MONEY} each financial year\.")
        if program == "family":
            pattern += (r" If you receive the Low Income Household Rebate, you will only receive a partial "
                        rf"Family Energy Rebate payment\. Retail customers will receive {MONEY} and "
                        rf"embedded network customers will receive {MONEY}\.")
    if not re.fullmatch(pattern, amount):
        raise ValueError("Check rebate amount wording and customer distinctions")


def parse(page, program, current):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete page")
    empty_page.no_next_page(page)
    _, title, items = PROGRAMS[program]
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    main = re.sub(r"<!--.*?-->|<(script|svg|style)\b.*?</\1>", "", main, flags=re.S)
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", main, re.S)
    if text(heading) != title:
        raise ValueError("Wrong rebate page")
    body = text(main)
    updated, = re.findall(r"Updated ([A-Za-z]+ [0-9]+, [0-9]{4})", body)
    stamp = datetime.strptime(updated, "%B %d, %Y").date()
    if stamp > current:
        raise ValueError("Future page update")
    (window, audience), = re.findall(r"check_circle Available now (Applications .+?) people Who it's for (.+?) Overview ", body)
    closing, = re.findall(r"close ([0-9]+ [A-Za-z]+ [0-9]{4})", window)
    deadline = datetime.strptime(closing, "%d %B %Y").date()
    if deadline < current or "open now" not in window or len(window) > 400:
        raise ValueError("Application window changed or date passed")
    if program not in ("family", "seniors") and not all(s in window for s in ("retail", "embedded network")):
        raise ValueError("Missing customer category")
    (amount, rules), = re.findall(r"How much is the rebate (.+?) Who can apply (.+?) How to apply", body)
    check_amount(program, amount)
    section, = re.findall(r"Who can apply(.*?)How to apply", main, re.S)
    if (section.count("<li") != items or section.count("</li>") != items
            or not rules.startswith("To be eligible,") or "be named on the" not in rules
            or (program == "seniors" and "cannot receive the Seniors Energy Rebate" not in rules)):
        raise ValueError("Changed or incomplete eligibility section")
    # Keep alternative cards within their parent requirement.
    def cards(match):
        labels = [text(x) for x in re.findall(r"<li\b[^>]*>(.*?)</li>", match[1], re.S)]
        if len(labels) != 4 or not all(labels):
            raise ValueError("Changed concession card list")
        return " " + " / ".join(labels)

    if program in ("low-income", "medical", "gas"):
        if section.count("<ul>") != 2 or section.count("</ul>") != 2:
            raise ValueError("Missing card list")
        section = re.sub(r"<ul>((?:(?!<ul>).)*?)</ul>", cards, section, flags=re.S)
    rules = text(re.sub(r"<li\b[^>]*>", " • ", section))
    return stamp.isoformat(), dict(name=title, amount_text=amount, customers=audience,
                                   application_text=window, who_can_apply=rules)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("program", choices=PROGRAMS)
    parser.add_argument("--json", action="store_true")
    url = BASE

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, OWNER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"nsw-energy-rebates: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        url += "/" + PROGRAMS[args.program][0] + "-rebate"
        page = nzfetch.fetch_text(url, timeout=15, max_bytes=900_000, allowed_hosts={"www.energy.nsw.gov.au"}, same_page=True)
        current = today()
        stamp, row = parse(page, args.program, current)
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, IndexError) as exc:
        return fail(6, f"Cannot verify NSW rebate page: {exc}")
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(total=1, returned=1, paging_complete=True, timezone="Australia/Sydney", note=NOTE)
    if (current - datetime.fromisoformat(stamp).date()).days > 366:
        meta["note"] += " Page over 366 days old. Terms may have changed."
    if args.json:
        print(json.dumps(result_envelope([row], meta), ensure_ascii=False))
    else:
        print(row["name"], f"updated {stamp} NSW", meta["note"], row["customers"], row["amount_text"],
              row["application_text"], row["who_can_apply"], LICENCE,
              f"Retrieved {meta['retrieved_at']} from {url}", sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
