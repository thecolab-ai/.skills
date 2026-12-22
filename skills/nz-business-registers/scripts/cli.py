#!/usr/bin/env python3
"""Look up New Zealand financial service providers and incorporated societies on their public registers."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

import nzfetch  # noqa: E402
import registers  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402
from registers import iso, one  # noqa: E402

PUBLISHER = "New Zealand Companies Office"
LICENCE = "CC BY 4.0 (Companies Office site content)"
REGISTERS = {
    "fsp": (registers.FSP_SEARCH, "Financial Service Providers Register"),
    "society": (registers.SOCIETY_SEARCH, "Incorporated Societies Register"),
}
STATUSES = {"registered": "registered", "external-administration": "externalAdmin", "dissolved": "dissolved", "removed": "removed"}
NOTES = {
    "fsp": "Registration is not a licence, an endorsement or proof that a provider is sound.",
    "society": "A society can be registered under the 1908 or the 2022 Act; the act field says which.",
}
NO_MATCH = ("Nothing on this register matches that name. Try fewer words or a former name. A missing entry does not show "
            "whether the organisation exists or needs to be registered.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def build_parser() -> argparse.ArgumentParser:
    root = Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=Parser)
    for kind, what in (("fsp", "financial service providers"), ("society", "incorporated societies")):
        search = commands.add_parser(f"{kind}-search", help=f"search {what} by name")
        search.add_argument("name", help="all or part of a current, former or trading name")
        if kind == "society":
            search.add_argument("--status", choices=sorted(STATUSES), help="only societies with this status")
        search.add_argument("--page", type=int, default=1, help=f"page of {registers.PAGE_SIZE} results (default 1)")
        search.add_argument("--json", action="store_true")
        get = commands.add_parser(f"{kind}-get", help="one record by register number or NZBN")
        get.add_argument("number", help="FSP number such as FSP550746, or NZBN" if kind == "fsp" else "society number or NZBN")
        if kind == "society":
            get.add_argument("--officers", action="store_true", help="also list the current officers the register publishes")
        get.add_argument("--json", action="store_true")
    return root


def summary(kind: str, row: dict) -> dict:
    values = row["values"]
    record = {"name": row["name"], "number": row["number"], "nzbn": row["nzbn"], "status": one(values, "Status"), "town": row["town"]}
    if not record["status"]:
        raise ValueError("a search result has no status")
    if kind == "fsp":
        record.update(trading_names=values.get("TradingName", []), other_names=values.get("OtherName", []),
                      registered=iso(one(values, "RegistrationDate")), deregistered=iso(one(values, "DeregistrationDate")))
    else:
        record.update(type=one(values, "Discriminant"), act=one(values, "Act"), incorporated=iso(one(values, "RegistrationDate")),
                      reregistered=iso(one(values, "ReregistrationDate")), previous_names=row["previous_names"])
    return record


def search(kind: str, args) -> tuple[list[dict], dict]:
    name = args.name.strip()
    if len(name) < 2 or len(name) > 100:
        raise InputError("give a name between 2 and 100 characters")
    if args.page < 1:
        raise InputError("--page must be 1 or more")
    visit = registers.Visit(nzfetch, REGISTERS[kind][0])
    try:
        found = visit.search(name, args.page, STATUSES.get(getattr(args, "status", None), ""))
    except LookupError as exc:
        raise InputError(str(exc)) from exc
    rows = [summary(kind, row) for row in found["rows"]]
    shown_to = found["first"] + len(rows) - 1 if rows else 0
    extra = {"total": found["total"], "returned": len(rows), "page": args.page, "complete": len(rows) == found["total"]}
    if not rows:
        extra["note"] = NO_MATCH
    elif shown_to < found["total"]:
        extra["next_page"] = args.page + 1
    return rows, extra


def get(kind: str, args) -> tuple[list[dict], dict]:
    number = args.number.strip().upper().replace(" ", "")
    if kind == "fsp" and re.fullmatch(r"\d{1,9}", number):
        number = f"FSP{number}"
    if not re.fullmatch(r"\d{13}|FSP\d{1,9}" if kind == "fsp" else r"\d{13}|\d{1,9}", number):
        raise InputError(f"{args.number!r} is not a register number or a 13-digit NZBN")
    visit = registers.Visit(nzfetch, REGISTERS[kind][0])
    found = visit.search(number)
    matches = [row for row in found["rows"] if number in (row["number"], row["nzbn"])]
    if not matches:
        if found["total"] > len(found["rows"]):
            raise ValueError("the register returned too many partial matches to find that number")
        raise InputError(f"no record numbered {number} on the {REGISTERS[kind][1]}")
    if len(matches) > 1:  # one organisation can have an old and a new registration under one NZBN
        raise InputError(f"{number} has {len(matches)} records; use a register number: " + ", ".join(
            f"{row['number']} ({one(row['values'], 'Status')})" for row in matches))
    row = matches[0]
    page = visit.open(row)
    record = {**summary(kind, row), "record_type": registers.heading(page)["kind"]}
    values = registers.attributes(page)
    if one(values, "Status") != record["status"]:
        raise ValueError("the search result and the record give different statuses")
    if kind == "fsp":
        record["annual_confirmation"] = one(values, "annualFilingMonthBox")
        services, schemes = registers.fsp_services(visit.tab("Financial Services", row["number"]))
        if record["status"] == "Registered" and not any(service["current"] for service in services):
            raise ValueError("no current services could be read for a registered provider")
        record.update(services=[s for s in services if s["current"]], past_services=[s for s in services if not s["current"]],
                      dispute_resolution_schemes=schemes)
        for service in services:
            del service["current"]
    else:
        names, statuses = registers.society_history(page)
        record.update(name_history=names, status_history=statuses)
        if args.officers:
            record["officers"] = registers.officers(visit.tab("Officers", row["number"]))
            if record["status"] == "Registered" and not record["officers"]:
                raise ValueError("no current officers could be read for a registered society")
    return [record], {"total": 1, "returned": 1, "complete": True}


def meta_for(kind: str) -> dict:
    url, name = REGISTERS[kind]
    return {**provenance(url, PUBLISHER, licence=LICENCE), "register": name}


def show(results: list[dict], meta: dict) -> None:
    for row in results:
        print(f"{row['name']} ({row['number']})")
        for key, value in row.items():
            if key in {"name", "number"} or value in (None, []):
                continue
            label = key.replace("_", " ")
            if isinstance(value, list) and isinstance(value[0], dict):
                print(f"  {label}:")
                for item in value:
                    print("    - " + "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in item.items() if v is not None))
            else:
                print(f"  {label}: {', '.join(value) if isinstance(value, list) else value}")
        print()
    print(f"{meta['returned']} of {meta['total']} results" + (f"; next: --page {meta['next_page']}" if meta.get("next_page") else ""))
    print(meta["note"])
    print(f"Source: {meta['register']}, {meta['source_url']}, live at {meta['retrieved_at']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    kind, retry_after = "society" if argv and argv[0].startswith("society") else "fsp", None
    try:
        args = build_parser().parse_args(argv)
        kind = args.command.split("-")[0]
        results, extra = (search if args.command.endswith("-search") else get)(kind, args)
        meta = {**meta_for(kind), "note": NOTES[kind], **extra}
        if args.json:
            print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
        else:
            show(results, meta)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.RateLimited as exc:
        code, message, retry_after = 4, f"network error: rate limited: {exc}", exc.retry_after
    except nzfetch.Blocked as exc:
        code, message = 4, f"network error: blocked: {exc}"
    except (nzfetch.FetchError, registers.Unavailable) as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, IndexError, KeyError, AttributeError) as exc:
        code, message = 6, f"source schema changed: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta_for(kind), retry_after=retry_after), indent=2, ensure_ascii=False))
    else:
        print(f"nz-business-registers: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
