#!/usr/bin/env python3
"""Search Brisbane City Council weed records by name and plant traits."""
from __future__ import annotations

import argparse
import html
import json
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import re
import unicodedata
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/brisbane-weeds"
PUBLISHER = "Brisbane City Council"
LICENCE = "© Brisbane City Council 2022, CC BY 4.0"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


EXPORT = SOURCE_URL + "/exports/json?limit=-1"
AEST = timezone(timedelta(hours=10))
PREFIX = "payload_fields_attributes_"
FIELDS = {
    "common_name": PREFIX + "primarycommonname",
    "botanical_name": PREFIX + "botanicalname",
    "aliases": "secondarycommonnames",
    "type": PREFIX + "weedtype",
    "leaf_form": PREFIX + "leafform",
    "arrangement": PREFIX + "leafarrangement",
    "flower": "flowercolour",
    "foliage": "foliagecolor",
    "flowering_time": PREFIX + "floweringtime",
}
TRAITS = ("type", "leaf_form", "arrangement", "flower", "foliage")
OPTIONAL = {"aliases", "flower", "flowering_time"}
SCOPE = ("Text matches in council records only. Read full botanical exclusions. "
         "Blank fields are unknown. No identification, legal status or control advice.")


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=12, max_bytes=2000000)


def record(raw):
    if not isinstance(raw, dict) or raw.get("payload_fields_type") != "weed":
        raise ValueError("Unexpected record type")
    row = {}
    for key, field in FIELDS.items():
        value = raw[field]
        if isinstance(value, str):
            value = html.unescape(value)
        if key in OPTIONAL and (value is None or isinstance(value, str) and not value.strip()):
            row[key] = None
        elif not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"Invalid {key}")
        else:
            row[key] = " ".join(value.split())
    return row


def matches(row, filters):
    for key, term in filters.items():
        if key == "name":
            if not any(term in plain(row[k] or "") for k in ("common_name", "aliases", "botanical_name")):
                return False
        elif term not in [plain(s) for s in (row[key] or "").split(",")]:
            return False
    return True


def parse(raw, count, filters):
    if not isinstance(raw, list) or not raw or len(raw) != count:
        raise ValueError("Empty or incomplete weed export")
    rows, skipped = [], []
    for pos, entry in enumerate(raw, 1):
        try:
            rows.append((pos, record(entry)))
        except (ValueError, KeyError) as exc:
            name = entry.get(FIELDS["common_name"]) if isinstance(entry, dict) else None
            skipped.append(dict(row=pos, name=name if isinstance(name, str) else None, reason=str(exc)))
    occurrences = Counter(tuple(row.values()) for _, row in rows)
    selected = []
    for pos, row in rows:
        if occurrences[tuple(row.values())] > 1:
            skipped.append(dict(row=pos, name=row["common_name"], reason="Duplicate entry"))
        elif matches(row, filters):
            selected.append(row)
    if not selected:
        if skipped:
            raise ValueError("No verifiable matches in incomplete weed records")
        raise InputError("No matching council records. Check spelling and trait labels.")
    return selected, sorted(skipped, key=lambda gap: gap["row"])


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Text in common name, botanical name or aliases")
    for field in TRAITS:
        parser.add_argument("--" + field.replace("_", "-"), help=f"Exact {field.replace('_', ' ')} label")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        filters = {k: plain(v) for k, v in vars(args).items() if k != "json" and v is not None}
        if "" in filters.values():
            raise InputError("Supply non-blank filters or omit them")
        data = fetch(SOURCE_URL)
        info = data["metas"]["default"]
        if (data["dataset_id"] != "brisbane-weeds" or info["publisher"] != PUBLISHER
                or info["license"] != "CC BY 4.0" or info["attributions"] != ["© Brisbane City Council 2022"]):
            raise ValueError("Unexpected dataset, attribution or licence")
        now = datetime.now(AEST)
        updated = date.fromisoformat(data["metas"]["custom"]["last-updated-custom"])
        modified = datetime.fromisoformat(info["modified"].replace("Z", "+00:00"))
        latest_allowed = now + timedelta(minutes=2)
        if updated > latest_allowed.date() or not modified.tzinfo or modified > latest_allowed:
            raise ValueError("Invalid council date")
        count = int(info["records_count"])
        rows, skipped = parse(fetch(EXPORT), count, filters)
        warning = SCOPE
        if (now.date() - updated).days > 2:
            warning += " Daily dataset over two days old. Current listings unconfirmed."
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=updated.isoformat())
        meta.update(export_url=EXPORT, modified=info["modified"], total=count, returned=len(rows),
                    paging_complete=True, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                    warning=warning)
        return result_envelope(rows, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(SOURCE_URL, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code, message = 6, f"Cannot verify council weed records: {exc}"
    return error_envelope(code, message, provenance(SOURCE_URL, PUBLISHER, licence=LICENCE))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, SOURCE_URL)
        print("Updated", m["latest_data"], "AEST. Retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "records.", m["warning"])
        for gap in m["skipped"]:
            print("Partial. Skipped row", gap["row"], gap["name"], gap["reason"])
        for row in data["results"]:
            print("\n" + row["common_name"], row["botanical_name"], sep=" | ")
            for key in ("aliases", *TRAITS, "flowering_time"):
                print(" ", key.replace("_", " ").capitalize(), row[key] or "unknown", sep="  ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
