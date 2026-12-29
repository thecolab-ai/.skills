#!/usr/bin/env python3
"""Search ACT threatened and protected native species list entries."""
import html
import re
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
URL = f"https://{HOST}/resource/yh5m-n9q2.json"
OWNER = "ACT Office of Nature Conservation"
LICENCE = "CC BY 3.0 AU"
FIELDS = ("acttaxonid", "scientificname", "vernacularname", "listedas", "taxonomicrank",
          "category", "actconservationstatus", "sourcelist", "taxonnotes", "dateoflisting",
          "eligibility_criteria", "ngunnawalname", "family", "subcategory")
LISTS = {"TNSL": "Threatened", "PNSL": "Protected"}
NAME_CREDIT = "Ngunnawal names © Winanggaay Ngunnawal Language Aboriginal Corporation"
NOTICE = "ACT snapshot only. Current legal status and local presence unknown. Counts are list entries."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(query):
    body, _, final = nzfetch.fetch_bytes(URL + "?" + query, allowed_hosts={HOST}, timeout=15,
                                        max_bytes=2000000, accept="application/json,*/*", expect_json=True)
    target = urlsplit(final)
    if (target._replace(query="", fragment="").geturl().removesuffix("/") != URL
            or sorted(parse_qsl(target.query, keep_blank_values=True)) != sorted(parse_qsl(query))):
        raise ValueError("Redirect changed the species dataset or query")
    reply = json.loads(body.decode("utf-8"))
    if not isinstance(reply, list):
        raise ValueError("Expected an array of species data")
    return reply


def parse_entry(item, required_taxonomy=()):
    if not isinstance(item, dict):
        raise ValueError("Invalid entry")
    row = {k: item.get(k) for k in FIELDS}
    if any(v is not None and not isinstance(v, str) for v in row.values()):
        raise ValueError("Invalid text field")
    if row["sourcelist"] not in LISTS:
        raise ValueError("Unknown source list")
    row["list"] = LISTS[row["sourcelist"]]
    detail = "dateoflisting" if row["sourcelist"] == "TNSL" else "eligibility_criteria"
    for field in ("acttaxonid", "scientificname", "listedas", "taxonomicrank",
                  "category", "actconservationstatus", detail, *required_taxonomy):
        if not (row[field] or "").strip():
            raise ValueError(f"Missing {field}")
    # Socrata omits null fields. A supplied blank label is malformed.
    for field in ("family", "subcategory"):
        if row[field] is not None and not row[field].strip():
            raise ValueError(f"Blank {field}")
    if not row["acttaxonid"].isdecimal():
        raise ValueError("Invalid ID")
    if row["dateoflisting"] is not None:
        row["dateoflisting"] = datetime.strptime(row["dateoflisting"], "%d/%m/%Y").date().isoformat()
    return row


def parse(data, summary, now, skipped=None, *, required_taxonomy=()):
    if (not isinstance(data, list) or len(data) > 2000
            or str(summary["count"]) != str(len(data))):
        raise ValueError("Missing or incomplete list")
    if not data:
        # Socrata omits the null max(:updated_at) field on a zero count.
        if summary not in ({"count": "0"}, {"count": "0", "max_updated_at": None}):
            raise ValueError("Unrecognised zero-count response")
        return [], None
    stamp = summary["max_updated_at"]
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > now:
        raise ValueError("Invalid source timestamp")
    if skipped is None:
        skipped = []
    candidates = []
    counts = Counter()
    for pos, item in enumerate(data, 1):
        fields = item if isinstance(item, dict) else {}
        name = next((fields[k] for k in ("scientificname", "listedas", "vernacularname", "acttaxonid")
                     if isinstance(fields.get(k), str) and fields[k].strip()), "unnamed")
        label = f"row {pos} {name}"
        # Different snapshot versions cannot be combined, even when counts agree.
        if fields.get(":updated_at") and fields[":updated_at"] != stamp:
            raise ValueError("Mixed updates")
        # A damaged copy can still make an otherwise readable key ambiguous.
        key = fields.get("acttaxonid"), fields.get("listedas")
        if all(isinstance(part, str) for part in key):
            counts[key] += 1
        try:
            if not fields.get(":updated_at"):
                raise ValueError("Missing update timestamp")
            row = parse_entry(item, required_taxonomy)
        except ValueError as exc:
            skipped.append(f"{label} ({exc})")
            continue
        candidates.append((key, label, row))
    rows = []
    for key, label, row in candidates:
        if counts[key] > 1:
            skipped.append(f"{label} (duplicate ID and listed name)")
        else:
            rows.append(row)
    return rows, updated


def folded(value):
    return plain(value)


def lookup(args, meta):
    filters = {"category": args.group, "actconservationstatus": args.status,
               "family": getattr(args, "family", None), "subcategory": getattr(args, "subcategory", None)}
    if not any([args.name, args.list, args.id, *filters.values()]) or any(
            term is not None and not folded(term) for term in (args.name, *filters.values())):
        raise InputError("Supply at least one nonblank filter")
    if args.id is not None and not args.id.isdecimal():
        raise InputError("Expected numeric ACT taxon ID")
    summary, = fetch("$select=count(*),max(:updated_at)")
    time.sleep(1)
    data = fetch(f"$select={','.join(FIELDS)},:updated_at&$limit=2001")
    now = datetime.now(timezone.utc)
    skipped = []
    required = [field for field in ("family", "subcategory") if filters[field]]
    rows, updated = parse(data, summary, now, skipped, required_taxonomy=required)
    matches = []
    for row in rows:
        if args.id and args.id != row["acttaxonid"]:
            continue
        if args.list and args.list != row["list"].lower():
            continue
        if any(v and folded(row[k]) != folded(v) for k, v in filters.items()):
            continue
        if args.name and not any(folded(args.name) in folded(row[k])
                                 for k in ("vernacularname", "scientificname", "listedas", "ngunnawalname")):
            continue
        matches.append(row)
    age = (now - updated).days if updated else None
    meta.update(retrieved_at=now.isoformat().replace("+00:00", "Z"), source_updated=summary.get("max_updated_at"),
                age_days=age, total=len(data), matched=len(matches), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                notice=("Snapshot over one year old. " if age and age > 365 else "") + NOTICE)
    present = {row["sourcelist"] for row in rows}
    missing = [label for key, label in LISTS.items() if key not in present]
    if any(r["ngunnawalname"] for r in matches):
        meta["name_credit"] = NAME_CREDIT
    if skipped:
        meta["notice"] += f" Partial snapshot. Skipped {len(skipped)} entries."
        if not matches:
            raise ValueError("Skipped entries may match the filters")
    elif not rows:
        meta["notice"] = "No entries listed. Protection unknown. " + NOTICE
    elif missing:
        meta["notice"] += f" No entries listed for {missing[0]}. Protection unknown."
    if rows and not matches and args.list not in [label.lower() for label in missing]:
        raise InputError("No matching entries in the ACT snapshot. Common names may be absent.")
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="common, Ngunnawal, scientific or listed name fragment")
    parser.add_argument("--id", help="exact ACT taxon ID")
    parser.add_argument("--group", help="exact group, e.g. Bird")
    parser.add_argument("--subcategory", help="exact subcategory, e.g. Orchid")
    parser.add_argument("--family", help="exact taxonomic family, e.g. Orchidaceae")
    parser.add_argument("--status", help="exact ACT conservation status")
    parser.add_argument("--list", choices=("threatened", "protected"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        payload = lookup(parser.parse_args(argv), meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        payload = error_envelope(6, f"Cannot verify species list: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
        if meta.get("partial"):
            print("Skipped", meta["skipped_count"], *meta["skipped"], file=sys.stderr)
    else:
        print(meta["notice"])
        for entry in meta["skipped"]:
            print("Skipped", entry)
        if "name_credit" in meta:
            print(meta["name_credit"])
        print(OWNER, LICENCE, URL, "updated", meta["source_updated"], "retrieved", meta["retrieved_at"])
        print(f"{meta['matched']}/{meta['total']} entries")
        for r in payload["results"]:
            print(r["acttaxonid"], r["vernacularname"] or "Common name unknown", "|",
                  r["scientificname"], r["taxonomicrank"], "|", r["category"])
            print("Family", r["family"] or "unknown", "| subcategory", r["subcategory"] or "unknown")
            if r["ngunnawalname"]:
                print("Ngunnawal", r["ngunnawalname"])
            print("Listed as", r["listedas"], "|", r["list"], "|", r["actconservationstatus"])
            print("Listed", r["dateoflisting"] or "date unknown", "| criteria",
                  r["eligibility_criteria"] or "unspecified")
            if r["taxonnotes"]:
                print(r["taxonnotes"])
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
