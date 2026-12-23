#!/usr/bin/env python3
"""Read Brisbane City Council household disposal options and restrictions."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/what-goes-in-my-bin"
PUBLISHER = "Brisbane City Council"
LICENCE = "CC BY 4.0"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


EXPORT = SOURCE_URL + "/exports/json?order_by=index%20asc&limit=-1"
OPTION_KEYS = ["option_1", "option_2", "option_3"]
NOTICE = ("Brisbane household item entries only. Retain the full item qualifiers and published note. "
          "The dataset modification date does not establish current acceptance at a particular site. Other item entries may list exceptions.")


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=12, max_bytes=2000000)


def normal(value):
    return " ".join(value.casefold().replace("–", "-").split())


def required(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or invalid council text")
    return value.strip()


def definitions(fields):
    # The field descriptions use curly quotes and an unmatched quote.
    descriptions = [f["description"] for f in fields if f["name"].startswith("option_")]
    if len(descriptions) != 3 or len(set(descriptions)) != 1:
        raise ValueError("Disposal option columns or definitions changed")
    terms = {}
    for line in required(descriptions[0]).splitlines():
        name, sep, desc = line.strip().rstrip(",").partition(":")
        name, desc = (s.strip(' “”"') for s in (name, desc))
        if not sep or not name or not desc or normal(name) in terms:
            raise ValueError("Unexpected disposal option definition")
        terms[normal(name)] = desc
    return terms


def item(raw, terms):
    ident = required(raw["index"])
    if not ident.isdigit() or sorted(k for k in raw if k.startswith("option_")) != OPTION_KEYS:
        raise ValueError("Unexpected item ID or option columns")
    note = required(raw["published_note"]) if raw["published_note"] is not None else None
    link = raw["published_note_url"]
    if link is not None and (urlsplit(required(link)).scheme != "https" or not urlsplit(link).hostname):
        raise ValueError("Unexpected note link")
    options = []
    for key in OPTION_KEYS:
        value = raw[key]
        if value is None:
            continue
        label = required(value)
        definition = terms[normal(label)]
        if not note and label not in ("Green bin", "Yellow bin", "Red bin"):
            raise ValueError("Missing note for special disposal option")
        options.append(dict(label=label, description=definition))
    if not options or raw["option_1"] is None:
        raise ValueError("Missing disposal option")
    return dict(index=ident, item_name=required(raw["item_name"]), options=options,
                published_note=note, published_note_url=link)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--item", help="Text in published item name. Omit for all entries.")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = normal(args.item or "")
        if args.item is not None and not term:
            raise InputError("Supply item text or omit --item")
        dataset = fetch(SOURCE_URL)
        info = dataset["metas"]["default"]
        if (dataset["dataset_id"] != "what-goes-in-my-bin" or info["publisher"] != PUBLISHER
                or info["license"] != LICENCE):
            raise ValueError("Unexpected dataset, publisher or licence")
        stamp = required(info["modified"])
        modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if not modified.tzinfo or modified > datetime.now(timezone.utc):
            raise ValueError("Invalid dataset modification date")
        terms = definitions(dataset["fields"])
        raw = fetch(EXPORT)
        if not isinstance(raw, list) or not raw or len(raw) != int(info["records_count"]):
            raise ValueError("Empty or incomplete council export")
        rows, skipped, seen = [], [], set()
        for pos, entry in enumerate(raw, 1):
            record = entry if isinstance(entry, dict) else {}
            index = record.get("index")
            index = index.strip() if isinstance(index, str) else None
            if index and index.isdigit():
                if index in seen:
                    raise ValueError("Repeated council item ID")
                seen.add(index)
            try:
                rows.append(item(record, terms))
            except (KeyError, ValueError, TypeError) as exc:
                name = record.get("item_name")
                skipped.append(dict(row=pos, index=index or None, reason=str(exc),
                                    item_name=(name.strip() or None) if isinstance(name, str) else None))
        selected = [r for r in rows if term in normal(r["item_name"])]
        if not selected:
            if skipped:
                raise ValueError("No verifiable match in incomplete council export")
            raise InputError("No matching item name. Try a shorter fragment or omit --item.")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=stamp)
        meta.update(export_url=EXPORT, total=len(raw), returned=len(selected),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, scope=NOTICE)
        return result_envelope(selected, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(SOURCE_URL, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code, message = 6, f"Cannot verify council disposal data: {exc}"
    return error_envelope(code, message, provenance(SOURCE_URL, PUBLISHER, licence=LICENCE))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(PUBLISHER, LICENCE, m["source_url"])
        print("Modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "items.", NOTICE)
        if m["partial"]:
            print("Partial export. Skipped", m["skipped_count"], "items:")
            for gap in m["skipped"]:
                print("Row", gap["row"], "ID", gap["index"], gap["item_name"], gap["reason"])
        for row in data["results"]:
            print("\n" + row["item_name"])
            if row["published_note"]:
                print(row["published_note"])
            for option in row["options"]:
                print(" •", option["label"], "—", option["description"])
            if row["published_note_url"]:
                print(row["published_note_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
