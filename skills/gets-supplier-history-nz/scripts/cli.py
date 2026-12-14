#!/usr/bin/env python3
"""Canonical Python CLI for gets-supplier-history-nz."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from history import compare
import sys

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.mbie.govt.nz/cross-government-functions/new-zealand-government-procurement-and-property/open-data"
PUBLISHER = "Ministry of Business, Innovation and Employment"
LICENCE = None


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def source_meta() -> dict[str, str]:
    # Pass latest_data only when stated by the source; retain cached retrieval times.
    return provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Compare two local MBIE GETS supplier exports")
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("compare", help="compare the original CSV files in release order")
    command.add_argument("before", type=Path)
    command.add_argument("after", type=Path)
    command.add_argument("--detail", choices=["none", "changes", "all"], default="none",
                         help="include only totals, changed records or all comparable RFx IDs")
    command.add_argument("--json", action="store_true", help="output a provenance envelope")
    try:
        args = parser.parse_args(argv)
        report = compare(args.before.read_bytes(), args.after.read_bytes(), args.detail)
    except (OSError, InputError):
        code, message = 2, "Supply two readable CSV paths and valid options. See compare --help."
    except (csv.Error, ValueError):
        code, message = 6, "Check supplier header, CSV encoding, records and report date order."
    else:
        if args.json:
            print(json.dumps(result_envelope([report], source_meta()), indent=2))
        else:
            for side in ("before", "after"):
                f = report[side]
                print(f"{side} {f['report']}  SHA-256 {f['sha256']}  multi-row IDs {f['multiple_ids']}")
            c = report["counts"]
            print(f"Single-row RFx IDs in both files  {c['common_single_ids']}")
            print(f"Label changes  {c['label_changes']}  usable  {c['usable_label_changes']}")
            if c["both_pass"]:
                print(f"NZBN changes  {c['nzbn_changes']} of {c['both_pass']} comparable")
            else:
                print("NZBN changes unavailable. No pairs passed both identifier checks.")
            print(f"NZBNs with contrasting profiles  {report['profile_controls']['contrasts']}")
            for row in report["rows"]:
                print(f"RFx {row['rfx']}  records {row['records']}  "
                      f"label changed {row['label_changed']}  NZBN changed {row['nzbn_changed']}")
            print("Check the original notices. The exports do not identify actual payments.")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, source_meta())))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
