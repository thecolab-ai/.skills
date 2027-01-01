#!/usr/bin/env python3
"""Check an exact surname or registration number on the NZ Podiatrists Board register."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "podiatristsboard.org.nz"
URL = f"https://{HOST}/search-register/"
OWNER = "Podiatrists Board"
NUMBER = r"[0-9]{2}-[0-9]{5}"
NOTE = ("The Board describes this as a copy. Update time and certificate dates unknown. "
        "Registration dates are historical. Confirm identity, status and conditions with the Board.")
COLUMNS = ["Registration No", "Surname", "First Names", "Practising Status", "Qualification(s)",
           "Date of Registration", "Scope(s) of Practice", "Conditions on Scope(s) of Practice", "Region", "Name"]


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


def require(ok):
    if not ok:
        raise ValueError("Unexpected register format")


def clean(value, optional=False):
    require(isinstance(value, str) and "\ufffd" not in value and "<" not in value)
    value = " ".join(html.unescape(value).split())
    require(value or optional)
    return value or None


def folded(value):
    return plain(value)


def entries(doc):
    require(doc.count("</html>") == 1 and f'<link rel="canonical" href="{URL}"' in doc)
    table, = re.findall(r'<table id="PRTable"[^>]*>(.*?)</table>', doc, re.S)
    require([clean(c) for c in re.findall(r"<th\b[^>]*>([^<]+)</th>", table)] == COLUMNS)
    script, = re.findall(r"jQuery\('#PRTable'\)\.DataTable\(\{(.*?)</script>", doc, re.S)
    data, = re.findall(r"\bdata:\s*(\[.*?\]),\s*bAutoWidth:", script, re.S)
    rendering = " ".join(script.split("bAutoWidth:", 1)[1].split())
    require("if (status == 'Registered, IM fee paid') status = 'Registered, not practising'; return status;"
            in rendering and rendering.count("if (status") == 1)
    require("conditionsText = 'None';" in rendering and "row.Scope3Conditions" in rendering)
    relations = re.findall(r"""\srel\s*=\s*("[^"]*"|'[^']*'|[^\s"'/>]+)""", doc, re.I)
    require(not any("next" in rel.strip("\"'").lower().split() for rel in relations))
    # Keep every number, even in a malformed row with duplicate JSON keys.
    records = json.loads(data, object_pairs_hook=tuple)
    require(isinstance(records, list) and records)
    numbers = Counter()
    has_qualifications = False
    for pairs in records:
        if isinstance(pairs, tuple):
            for key, value in pairs:
                if key == "RegistrationNo" and isinstance(value, str):
                    numbers[html.unescape(value).strip()] += 1
                if key == "Qualifications":
                    has_qualifications = True
    # Older tables without qualification data can still answer the original lookup.
    if has_qualifications or "Qualifications" in rendering:
        require("'data': 'Qualifications', 'render': function(data, type, row) { "
                "return '<br />' + row.Qualifications; }" in rendering)
    rows, skipped = [], []
    for index, pairs in enumerate(records, 1):
        label = f"row {index}"
        try:
            require(isinstance(pairs, tuple))
            record = dict(pairs)
            require(len(record) == len(pairs))
            number = clean(record.get("RegistrationNo"))
            require(re.fullmatch(NUMBER, number))
            label += f" ({number})"
            require(numbers[number] == 1)
            rows.append(displayed(number, clean(record.get("Surname")), record))
        except ValueError:
            skipped.append(label)
    return rows, skipped


def displayed(number, surname, record):
    names = [clean(record.get("FirstName")), clean(record.get("MiddleName"), optional=True)]
    status = clean(record.get("PractisingStatus"))
    if status == "Registered, IM fee paid":
        status = "Registered, not practising"
    registered = datetime.strptime(clean(record.get("RegistrationDate")), "%Y-%m-%dT00:00:00").date()
    require(registered <= datetime.now(NZ).date())
    require(not any(re.fullmatch(r"Scope(?:[4-9]|[0-9]{2,})(?:Conditions)?", k) for k in record))
    scopes, conditions = [], []
    for i in range(1, 4):
        scope = clean(record.get(f"Scope{i}"), optional=True)
        condition = clean(record.get(f"Scope{i}Conditions"), optional=True)
        if scope:
            scopes.append(scope)
        if condition:
            require(scope)
            conditions.append(dict(scope=scope, text=condition))
    return dict(number=number, surname=surname, first_names=" ".join(filter(None, names)),
                qualifications=(clean(record["Qualifications"], optional=True)
                                if record.get("Qualifications") is not None else None),
                practising_status=status, registration_date=registered.isoformat(),
                scopes=scopes or None, conditions=conditions, region=clean(record.get("Location"), optional=True))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    who = parser.add_mutually_exclusive_group(required=True)
    who.add_argument("--surname", help="Exact surname, ignoring case")
    who.add_argument("--number", help="Exact public registration number including the hyphen")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        surname = folded((args.surname or "").strip())
        if args.number is not None:
            args.number = re.sub(r"\s*[-\u2010-\u2015\u2212]\s*", "-", args.number.strip())
            if not re.fullmatch(NUMBER, args.number):
                raise Invalid("Use the registration number as two digits, a hyphen and five digits.")
        elif not surname:
            raise Invalid("Provide a nonblank surname.")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected register redirect")
        doc = raw.decode("utf-8", "replace")
        rows, skipped = entries(doc)
        results = [r for r in rows if (r["number"] == args.number if args.number
                                      else folded(r["surname"]) == surname)]
        meta = provenance(URL, OWNER, licence="© Podiatrists Board. All rights reserved.",
                          latest_data=max((r["registration_date"] for r in results), default=None))
        meta.update(total=len(rows) + len(skipped), returned=len(results), paging_complete=True,
                    register_updated=None, note=NOTE)
        if skipped:
            meta.update(skipped_count=len(skipped), skipped=skipped)
            if not results:
                return error_envelope(6, "Incomplete register. Cannot verify this lookup.", meta)
        if not results:
            return error_envelope(2, "No exact match in this copy. Registration status unknown.", meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Register fields, dates or display rules missing or changed.", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
        return out.get("error", {}).get("code", 0)
    m = out["meta"]
    if m.get("skipped"):
        print("Skipped", m["skipped_count"], "unverified entries –", ", ".join(m["skipped"]), file=sys.stderr)
    if "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "matches in", m["total"], "entries.", m["note"])
        for r in out["results"]:
            print(r["number"], r["first_names"], r["surname"], "|", r["practising_status"],
                  "| registered", r["registration_date"], "| region", r["region"] or "unknown")
            print("Qualifications", r["qualifications"] or "unknown")
            print("Scopes", ", ".join(r["scopes"] or ["unknown"]))
            if not r["conditions"]:
                print("Conditions listed: None")
            for c in r["conditions"]:
                print("Condition", c["scope"], c["text"], sep=" | ")
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
