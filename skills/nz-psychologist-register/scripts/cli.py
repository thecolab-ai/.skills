#!/usr/bin/env python3
"""Look up a registration number or exact surname on the NZ Psychologists Board register."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "New Zealand Psychologists Board"
URL = "https://psychologistsboard.org.nz/search-register/"
CURRENT = "Registered, current practising certificate"
STATUSES = {CURRENT, "Registered, but not practising", "Registered, not practising (in default)",
            "Practising Certificate suspended", "Registration suspended"}
NUMBER = r"[0-9]{2}-[0-9]{5}"
HEADERS = ["Registration No", "Surname", "First Names", "Status", "APC Valid", "Qualification(s)",
           "Date of Registration", "Scope(s) of Practice", "Conditions on Scope(s) of Practice",
           "Other Information", "Name"]
NOTICE = ("Register update date and completeness unknown. Practitioners may be temporarily absent. "
          "Check the Board entry for full conditions and current information. No eligibility assessment.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    if not isinstance(value, str):
        raise ValueError("Unexpected register field type")
    value = " ".join(html.unescape(re.sub("</?i>", "", value)).split())
    if not value or "<" in value or ">" in value:
        raise ValueError("Unreadable register field")
    return value


def normal(name):
    return plain(name)


def date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", value):
        raise ValueError("Missing or changed register date")
    return datetime.strptime(value, "%d/%m/%Y").date()


def listing(row, today):
    status = text(row["PractisingStatus"])
    registered = date(row["RegistrationDate"])
    if status not in STATUSES or registered > today:
        raise ValueError("Unexpected status or future registration date")
    start = end = None
    # The Board displays N/A for every other status, even when stored dates exist.
    if status == CURRENT:
        start, end = date(row["CertStartDate"]), date(row["CertExpiryDate"])
        if not start <= today <= end:
            raise ValueError("APC dates disagree with the displayed current status. Check the register directly.")
    scopes = []
    for key in ("Scope1", "Scope2", "Scope3"):
        label, conditions = row[key], row[key + "Conditions"]
        if not isinstance(conditions, str) or not isinstance(label, str):
            raise ValueError("Cannot verify scopes and conditions")
        if label:
            scopes.append(dict(scope=text(label), conditions_listed=bool(conditions)))
        elif conditions or key == "Scope1":
            raise ValueError("Missing scope")
    return dict(number=row["RegistrationNo"], surname=text(row["Surname"]), first_names=text(row["FirstName"]),
                registration_date=registered.isoformat(), practising_status=status,
                apc_start=start.isoformat() if start else None, apc_expiry=end.isoformat() if end else None,
                scopes=scopes)


def search(body, number, surname, today):
    if "</html>" not in body or "\ufffd" in body:
        raise ValueError("Incomplete register page")
    empty_page.whole_list(body)
    table, = re.findall(r'<table id="PRTable"[^>]*>(.*?)</table>', body, re.S)
    headers = [text(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    script, = re.findall(r"\$\('#PRTable'\)\.DataTable\(\{(.*?)</script>", body, re.S)
    if (headers != HEADERS or f"row.PractisingStatus == '{CURRENT}'" not in script
            or "return row.CertStartDate + ' - ' + row.CertExpiryDate;" not in script
            or "return 'N/A';" not in script or "row.Scope3Conditions" not in script):
        raise ValueError("Register display rules changed")
    payload, = re.findall(r"^\s*data: (\[.*\]),\s*$", script, re.M)
    rows = empty_page.no_error(json.loads(payload))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Empty or invalid register")
    seen, results = set(), []
    for row in rows:
        key = row["RegistrationNo"]
        if not isinstance(key, str) or not re.fullmatch(NUMBER, key) or key in seen:
            raise ValueError("Invalid or repeated registration number")
        seen.add(key)
        name = normal(text(row["Surname"]))
        if (key == number if number else name == surname):
            results.append(listing(row, today))
    if not results:
        raise Invalid("No exact match on the displayed register. " + NOTICE)
    return results


def run(argv):
    info = provenance(URL, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--surname", help="exact displayed surname, case insensitive")
    group.add_argument("--number", help="registration number NN-NNNNN")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        surname = normal(args.surname or "")
        if args.number is not None:
            if not re.fullmatch(NUMBER, args.number):
                raise Invalid("Supply the registration number in NN-NNNNN format")
        elif not any(c.isalpha() for c in surname):
            raise Invalid("Supply an exact surname")
        page = nzfetch.fetch_text(URL, allowed_hosts={"psychologistsboard.org.nz"}, max_bytes=8_000_000, timeout=20, same_page=True)
        today = nztime.now().date()
        rows = search(page, args.number, surname, today)
        info = provenance(URL, OWNER)
        info.update(returned=len(rows), total=len(rows), paging_complete=True, register_updated=None,
                    checked_nz=today.isoformat(), notice=NOTICE)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify Board register: {exc}", info)


def main(argv):
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print(meta["total"], "exact matches.", NOTICE)
        for row in out["results"]:
            print(row["number"], row["first_names"], row["surname"], "| registered", row["registration_date"])
            print(row["practising_status"], "| APC", row["apc_start"] or "N/A", row["apc_expiry"] or "")
            for scope in row["scopes"]:
                print(" ", scope["scope"], "| conditions listed" if scope["conditions_listed"] else "| no conditions displayed")
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
