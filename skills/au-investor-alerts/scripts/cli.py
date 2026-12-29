#!/usr/bin/env python3
"""Search Moneysmart's full ASIC Investor Alert List download locally."""
import argparse
import html
import re
import unicodedata
import json
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://static.moneysmart.gov.au/_data/investor-alert-list.json"
PAGE = "https://moneysmart.gov.au/check-and-report-scams/investor-alert-list"
TERMS = "Investor Alert List open licence https://moneysmart.gov.au/about-us/copyright"
NOTICE = ("The Investor Alert List is not exhaustive and is based on the information available to ASIC "
          "at the time of publication. A text match does not establish identity. Imposter alerts refer "
          "to impersonators. Absence does not establish safety.")
CATEGORIES = ("Unlicensed", "Unlicensed (Legacy)", "Imposter")


def plain(text, *, website=False):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = str(text or "")
    if not website:
        text = html.unescape(text)
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    # In URL text a hyphen is significant, even at the edge of a query.
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", "-" if website else " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def normal(text):
    return " ".join(text.casefold().split())


def labels(row, field):
    values = row[field]
    if values is None:
        return []
    if not isinstance(values, list) or not all(isinstance(v, str) and "\ufffd" not in v for v in values):
        raise ValueError(f"Invalid {field}")
    return values


def impersonated_names(row):
    """The page shows the registered parties separately, only for Imposter alerts."""
    companies = row.get("realCompany")
    if companies is None:
        return []
    if not isinstance(companies, list):
        raise ValueError("Invalid registered business list")
    names = []
    for company in companies:
        name = company.get("realCompanyName") if isinstance(company, dict) else None
        if not isinstance(name, str) or "\ufffd" in name:
            raise ValueError("Invalid registered business name")
        name = " ".join(name.split())
        if not name.isprintable():
            raise ValueError("Invalid registered business name")
        if name:
            names.append(name)
    return names


def alert(row, today, seen):
    if not isinstance(row, dict):
        raise ValueError("Invalid alert")
    ident = row["uniqueIdentifier"]
    name = row["nameMandatory"]
    category = row["investorAlertCategoryMandatory"]
    if (type(ident) is not int or ident <= 0 or ident in seen or category not in CATEGORIES
            or not isinstance(name, str) or not name.strip() or "\ufffd" in name or not name.isprintable()):
        raise ValueError("Invalid alert ID, name or category")
    added, updated = row["dateAdded"], row["dateUpdated"]
    if not isinstance(updated, str) or (added is not None and not isinstance(added, str)):
        raise ValueError("Invalid date fields")
    stamp = date.fromisoformat(updated)
    if stamp > today or (added is not None and date.fromisoformat(added) > stamp):
        raise ValueError("Inconsistent alert dates")
    if added is None and category != "Unlicensed (Legacy)":
        raise ValueError("Missing first publication date")
    fields = {"name": [name], "alias": labels(row, "otherInformationAliases"), "website": labels(row, "websites")}
    if category == "Imposter":
        fields["impersonated_business"] = impersonated_names(row)
    return ident, name, category, added, stamp, fields


def search(records, query, today, skipped=None):
    if not isinstance(records, list) or not records:
        raise ValueError("Missing or changed full list")
    seen = set()
    latest = date.min
    matches = []
    needle = plain(query)
    website_needle = plain(query, website=True)
    for index, row in enumerate(records):
        try:
            ident, name, category, added, stamp, fields = alert(row, today, seen)
        except (ValueError, KeyError, TypeError) as exc:
            if skipped is None:
                raise
            record = row if isinstance(row, dict) else {}
            ident, name = record.get("uniqueIdentifier"), record.get("nameMandatory")
            skipped.append(dict(index=index, alert_id=ident if type(ident) is int else None,
                                listed_name=name if isinstance(name, str) and name.isprintable() else None,
                                reason=str(exc)))
            continue
        seen.add(ident)
        latest = max(latest, stamp)
        hits = []
        for field, texts in fields.items():
            website = field == "website"
            term = website_needle if website else needle
            if term and any(term in plain(s, website=website) for s in texts):
                hits.append(field)
        if hits:
            slug = re.sub(r"\W+", "-", name, flags=re.ASCII).lower()
            result = dict(alert_id=ident, listed_name=name, category=category, matched_fields=hits,
                          first_published=added, updated=stamp.isoformat() if added else "Pre 2023",
                          alert_url=f"{PAGE}#!{slug}-{ident}")
            if category == "Imposter":
                result["impersonated_businesses"] = fields["impersonated_business"]
            matches.append((stamp, result))
    # Moneysmart sorts the raw update dates, preserving file order for ties.
    matches.sort(key=lambda pair: pair[0], reverse=True)
    return [result for _, result in matches], latest


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="part of name, alias, listed website or impersonated business")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    meta = provenance(BASE, "ASIC Moneysmart", licence=TERMS)
    meta.update(list_page=PAGE, notice=NOTICE)
    try:
        args = parser.parse_args(argv)
        query = normal(args.query)
        if not plain(query) or not 2 <= len(query) <= 200 or not 1 <= args.limit <= 50 or args.offset < 0:
            raise InputError("Use 2–200 characters, limit 1–50 and nonnegative offset")
        raw, _, final = nzfetch.fetch_bytes(
            BASE, timeout=15, max_bytes=12_000_000, allowed_hosts={"static.moneysmart.gov.au"},
            expect_json=True, accept="application/json,*/*")
        if final.split("#", 1)[0].removesuffix("/") != BASE.removesuffix("/"):
            raise ValueError("Redirect changed the requested source")
        records = json.loads(raw.decode("utf-8"))
        meta.update(provenance(BASE, "ASIC Moneysmart", licence=TERMS))
        meta["credit"] = "Source: Moneysmart website, moneysmart.gov.au, " + date.fromisoformat(
            meta["retrieved_at"][:10]).strftime("%d/%m/%Y UTC")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        skipped = []
        hits, latest = search(records, query, today, skipped)
        meta.update(searched=len(records), total=len(hits), offset=args.offset, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, complete=False)
        if latest != date.min:
            meta.update(latest_data=latest.isoformat(), possibly_stale=(today - latest).days > 30)
        if skipped and args.offset >= len(hits):
            return error_envelope(6, "Skipped alerts prevent verification of this search. Safety unknown.", meta)
        if not hits:
            raise InputError("No matching name, alias, website or impersonated business in the download. Safety unknown.")
        if args.offset >= len(hits):
            raise InputError("Offset beyond matched records")
        rows = hits[args.offset:args.offset + args.limit]
        end = args.offset + len(rows)
        meta.update(returned=len(rows), next_offset=end if end < len(hits) else None,
                    complete=not skipped and len(rows) == len(hits))
        return result_envelope(rows, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Sydney time zone data unavailable"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Investor Alert List: {exc}"
    return error_envelope(code, message, meta)


def main(argv):
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        stream = sys.stderr if "error" in data else sys.stdout
        if "credit" in meta:
            print(meta["credit"], file=stream)
        print(meta["notice"], file=stream)
        if meta.get("partial"):
            print("Skipped", meta["skipped_count"], meta["skipped"], file=stream)
        if "latest_data" in meta:
            print("{searched} alerts searched | most recent record {latest_data} | {total} matches".format(**meta), file=stream)
            if meta["possibly_stale"]:
                print("Possibly stale: last record update over 30 days ago", file=stream)
        if "error" in data:
            print(data["error"]["message"], file=stream)
        else:
            print("Showing {returned} from offset {offset} | next offset {next_offset}".format(**meta))
            for row in data["results"]:
                print("#{alert_id} | {category} | {listed_name} | updated {updated}".format(**row),
                      "| first published", row["first_published"] or "unknown", "| matched", ", ".join(row["matched_fields"]))
                if row.get("impersonated_businesses"):
                    print("Registered businesses being impersonated (unconnected to the imposter):",
                          " | ".join(row["impersonated_businesses"]))
                print(row["alert_url"])
        print(PAGE, BASE, meta["retrieved_at"], sep="\n", file=stream)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
