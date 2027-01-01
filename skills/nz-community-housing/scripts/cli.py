#!/usr/bin/env python3
"""Search the displayed New Zealand CHRA provider register by organisation name."""
import html, re, unicodedata
import argparse
from collections import Counter
import json
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Community Housing Regulatory Authority"
SITE = "https://www.chra.hud.govt.nz"
PATH = "/about-chra/the-register"
INDEX = SITE + PATH
LICENCE = "Crown copyright, CC BY 4.0 unless otherwise stated"
STANDARDS = ["Governance", "Management", "Financial Viability", "Tenancy Management",
             "Property & Asset Management"]
NOTE = ("Displayed CHRA rows only. Possible result cap and unknown update date. "
        "Check the provider link for notices and changes. No vacancy or eligibility information.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect to a different resource")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    value = " ".join(html.unescape(text).split())
    if not value:
        raise ValueError("Blank register field.")
    return value


def single(pattern, text):
    values = re.findall(pattern, text, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated register field.")
    return clean(values[0])


def fetch(url):
    page = fetch_text(url, allowed_hosts={"www.chra.hud.govt.nz"}, max_bytes=2_000_000, timeout=12)
    if page.count("</html>") != 1 or (url != INDEX and "\ufffd" in page):
        raise ValueError("Incomplete register page.")
    return page


def provider(row, key):
    cells = re.findall(r"<td>(.*?)</td>", row, re.S)
    if len(cells) != 8 or row.count("<td") != len(cells):
        raise ValueError("Register columns changed.")
    name = single(r'class="registry__cell-title">([^<]+)</span>', cells[0])
    status = single(r'class="registry__cell-status-text">([^<]+)</span>', cells[-2])
    if (name != single(r'class="registry__cell-header-title">([^<]+)</span>', cells[0])
            or status != single(r'class="registry__cell-header-status-value">([^<]+)</span>', cells[0])):
        raise ValueError("Inconsistent provider name or status.")
    links = re.findall(r'href="(' + PATH + r'/[a-z0-9-]+)"', row)
    if len(links) != 2 or links[0] != links[1]:
        raise ValueError("Missing or inconsistent provider link.")
    labels = {}
    for standard, cell in zip(STANDARDS, cells[1:6]):
        icon = single(r'class="icon icon-registry-([a-z-]+)"', cell)
        label = single(r'class="registry__cell-label-text">([^<]+)</span>', cell)
        if label != standard.upper() or icon not in key:
            raise ValueError("Unrecognised performance standard or icon.")
        labels[standard] = key[icon]
    return dict(organisation=name, registration_status=status, performance_standards=labels, url=SITE + links[0])


def register(page):
    legend = re.findall(r'<i class="icon icon-registry-([a-z-]+)"></i>\s*</span>\s*'
                        r'<span class="compliance-key__label">([^<]+)</span>', page)
    key = dict(legend)
    if not key or len(key) != len(set(legend)) or any(not v.strip() for v in key.values()):
        raise ValueError("Unverifiable compliance key.")
    table, = re.findall(r'<table class="registry__results"[^>]*>(.*?)</table>', page, re.S)
    header = [clean(v) for v in re.findall(r'<th[^>]*>\s*(?:<span[^>]*>)?([^<]+)(?:</span>\s*)?</th>', table)]
    if header != ["Organisation", *STANDARDS, "Status"]:
        raise ValueError("Unexpected register headings.")
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    if "\ufffd" in page.replace(body, "", 1):
        raise ValueError("Unreadable register headings or key.")
    rows = re.findall(r'(<tr\b[^>]*>)(.*?)</tr>', body, re.S)
    if re.search(r"""rel\s*=\s*(?:['"][^'"<>]*\s|['"]?)next\b|[?&]page=\d""", page, re.I):
        raise ValueError("Incomplete register.")
    if not rows or len(rows) != body.count("<tr") or len(rows) != body.count("</tr>"):
        raise ValueError("Missing or malformed register rows.")
    verified, skipped = [], []
    for position, (tag, row) in enumerate(rows, 1):
        try:
            if tag != '<tr class="registry__row">' or "\ufffd" in row:
                raise ValueError("Unexpected register row markup.")
            verified.append((position, provider(row, key)))
        except ValueError as exc:
            names = re.findall(r'class="registry__cell-(?:header-)?title">([^<]+)</span>', row)
            name = html.unescape(names[0]).strip() if len(set(names)) == 1 else None
            skipped.append(dict(position=position, organisation=name, reason=str(exc)))
    counts = Counter(item["url"] for _, item in verified)
    results = []
    for position, item in verified:
        if counts[item["url"]] > 1:
            skipped.append(dict(position=position, organisation=item["organisation"], reason="Repeated link."))
        else:
            results.append(item)
    if not results:
        raise ValueError("No verifiable provider rows.")
    return results, skipped


def add_detail(row, page):
    def value(label, group="detail"):
        return single(rf'<span class="register-detail-page__{group}-label">{label}:</span>\s*'
                      rf'<span class="register-detail-page__{group}-value">([^<]+)</span>', page)

    def optional(label, marker=None):
        # A changed NZBN label must not turn a supplied identifier into an omission.
        occurrences = re.findall(rf">\s*{marker or label}\b", page, re.I)
        if len(occurrences) > 1:
            raise ValueError(f"Repeated {label} field.")
        return value(label) if occurrences else None

    name = single(r'<h1 class="register-detail-page__title">([^<]+)</h1>', page)
    if name != row["organisation"] or value("Status", "meta") != row["registration_status"]:
        raise ValueError("Detail and register disagree.")
    printed = value("Registration Date").replace(" Sept ", " Sep ")
    try:
        stamp = datetime.strptime(printed, "%d %b %Y").date()
    except ValueError:
        stamp = datetime.strptime(printed, "%d %B %Y").date()
    number = value("Provider Number", "meta")
    nzbn = optional("NZBN Number", "NZBN")
    legal_number = optional("Legal Entity Registration Number")
    if (not re.fullmatch(r"RA[0-9]+", number)
            or (nzbn is not None and not re.fullmatch(r"[0-9]{13}", nzbn))
            or (nzbn is None and not re.search("[0-9]", legal_number or ""))
            or stamp > nztime.now().date()):
        raise ValueError("Unverified provider identifiers or future registration date.")
    locations = single(r'<h3 class="register-detail-page__locations-title">Operating locations</h3>\s*'
                       r'<span class="register-detail-page__locations-list">([^<]+)</span>', page)
    row.update(provider_number=number, nzbn=nzbn, registration_date=stamp.isoformat(),
               entity_type=optional("Entity Type"), legal_entity_registration_number=legal_number,
               registration_class=value("Class of Registration"), operating_locations=locations)


def run(argv):
    meta = provenance(INDEX, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("name")
        parser.add_argument("--detail", action="store_true", help="Require one match and read its record")
        parser.add_argument("--json", action="store_true")
        query = parser.parse_args(argv)
        term = plain(query.name.strip())
        if not any(c.isalpha() for c in term):
            raise Invalid("Enter an organisation name or part of it.")
        rows, skipped = register(fetch(INDEX))
        meta = provenance(INDEX, OWNER, licence=LICENCE)
        meta.update(displayed_register_rows=len(rows) + len(skipped), partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        matches = [r for r in rows if term in plain(r["organisation"])]
        if skipped and not matches:
            raise ValueError("Skipped rows prevent verification of this search.")
        if not matches:
            raise Invalid("No matching verified displayed organisation. Registration is unknown.")
        if query.detail:
            if len(matches) != 1:
                raise Invalid("Multiple displayed matches. Refine the name or omit --detail.")
            row = matches[0]
            meta["detail_url"] = row["url"]
            add_detail(row, fetch(row["url"]))
            row["retrieved_at"] = provenance(row["url"], OWNER)["retrieved_at"]
        meta.update(returned=len(matches), displayed_matches=len(matches),
                    total=None, paging_complete=None, page_updated=None, note=NOTE)
        return result_envelope(matches, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify CHRA register data: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {INDEX} | retrieved {meta['retrieved_at']}")
        print("{returned} matches in {displayed_register_rows} displayed rows".format(**meta))
        print(meta["note"])
        if meta["partial"]:
            print("Partial register. Skipped", meta["skipped_count"], meta["skipped"])
        for row in out["results"]:
            print("{organisation} | {registration_status} | {url}".format(**row))
            for standard, label in row["performance_standards"].items():
                print(" ", standard, "|", label)
            if "nzbn" in row:
                print("{provider_number} | {registration_class} | registered {registration_date} NZ"
                      " | {operating_locations} | retrieved {retrieved_at}".format(**row))
                print("NZBN", row["nzbn"] or "not listed")
                if row["entity_type"]:
                    print("Entity type", row["entity_type"])
                if row["legal_entity_registration_number"]:
                    print("Legal entity registration number", row["legal_entity_registration_number"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
