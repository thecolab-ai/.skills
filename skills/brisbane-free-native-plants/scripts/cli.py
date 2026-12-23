#!/usr/bin/env python3
"""Read Brisbane City Council Free Native Plants species and wildlife labels."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/free-native-plants-species"
PUBLISHER = "Brisbane City Council"
LICENCE = "© Brisbane City Council 2025, CC BY 4.0"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


EXPORT = SOURCE_URL + "/exports/json?order_by=index%20asc&limit=-1"
PROGRAM = "https://www.brisbane.qld.gov.au/environment-and-water/plants--trees-and-gardening/free-native-plants-program"
NOTE = ("Program list only. Species may be seasonal or substituted. Nursery stock and individual "
        "plant suitability unknown. A plant can appear in several size groups.")
LABELS = ("species", "type", "attracts")
DESCRIPTION = "description_and_growing_requirements"


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=12, max_bytes=1000000)


def clean(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or unreadable council text")
    return " ".join(value.split())


def plants(raw, count):
    if not isinstance(raw, list) or not raw or len(raw) != count:
        raise ValueError("Empty or incomplete plant export")
    counts = Counter(r["index"] for r in raw if isinstance(r, dict) and type(r.get("index")) is int)
    rows, skipped = [], []
    for pos, row in enumerate(raw, 1):
        key = row.get("index") if isinstance(row, dict) else None
        try:
            if type(key) is not int:
                raise ValueError("Missing council index")
            if counts[key] > 1:
                raise ValueError("Duplicate council index")
            entry = {k: clean(row[k]) for k in (*LABELS, DESCRIPTION)}
        except (ValueError, KeyError) as exc:
            name = row.get("species") if isinstance(row, dict) else None
            skipped.append(dict(row=pos, index=key if type(key) is int else None,
                                species=name if isinstance(name, str) else None, reason=str(exc)))
            continue
        rows.append(dict(index=key, **entry))
    return rows, skipped


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    for label in LABELS:
        parser.add_argument("--" + label, help=f"Text in the {label} column")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        terms = {}
        for label in LABELS:
            value = getattr(args, label)
            if value is not None:
                if not value.strip():
                    raise InputError(f"Supply text or omit --{label}")
                terms[label] = clean(value).casefold()
        dataset = fetch(SOURCE_URL)
        info = dataset["metas"]["default"]
        if (dataset["dataset_id"] != "free-native-plants-species" or info["publisher"] != PUBLISHER
                or info["license"] != "CC BY 4.0"):
            raise ValueError("Unexpected dataset, publisher or licence")
        stamp = clean(info["modified"])
        modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        if not modified.tzinfo or modified > now:
            raise ValueError("Invalid dataset modification time")
        rows, skipped = plants(fetch(EXPORT), int(info["records_count"]))
        selected = [r for r in rows if all(v in r[k].casefold() for k, v in terms.items())]
        if not selected:
            if skipped:
                raise ValueError("No verifiable match in incomplete species list")
            raise InputError("No matching entry. Try fewer filters or shorter text.")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=stamp)
        scope = NOTE
        if (now - modified).days > 365:
            scope += " Dataset over one year old. Current program list unconfirmed."
        meta.update(export_url=EXPORT, program_url=PROGRAM, total=len(rows) + len(skipped),
                    returned=len(selected), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, scope=scope)
        return result_envelope(selected, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(SOURCE_URL, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify plant list: {exc}"
    return error_envelope(code, message, provenance(SOURCE_URL, PUBLISHER, licence=LICENCE))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, m["source_url"])
        print("Modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "entries.", m["scope"], PROGRAM)
        for skipped in m["skipped"]:
            print("Partial. Skipped row", skipped["row"], skipped["species"], skipped["reason"])
        for row in data["results"]:
            print("\n" + row["species"], row["type"], "Attracts " + row["attracts"], sep=" | ")
            print(row[DESCRIPTION])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
