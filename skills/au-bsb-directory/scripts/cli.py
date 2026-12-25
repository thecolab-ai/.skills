#!/usr/bin/env python3
"""Read one six-digit Australian BSB from the monthly AusPayNet directory."""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "auspaynetbsbpublic.blob.core.windows.net"
BASE = "https://auspaynetbsbpublic.blob.core.windows.net/bsb-reports/BSBDirectoryFullIncludingNPP.txt"
OWNER = "Australian Payments Network Limited"
TERMS = "© AusPayNet. Website Terms of Use https://auspaynet.com.au/terms"
STREAMS = {"P": "Paper", "E": "Electronic", "H": "High Value", "N": "Real Time (New Payments Platform)"}
NOTE = ("Directory listing only. No account, payment route or branch service verification. "
        "Missing N does not rule out NPP reachability. Referral text is not a routing instruction.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse(text, code, today):
    lines = text.splitlines()
    if len(lines) < 2 or any(len(line) != 111 or not line.isprintable() for line in lines):
        raise ValueError("Incomplete fixed-width BSB file")
    header = re.fullmatch(r"HEADER RECORD +Effective Date: (.{11}) +File Created At: (.{20}) +Report Number: ([0-9]+) *",
                          lines[0])
    trailer = re.fullmatch(r"TRAILER RECORD +Total number of records \(except header and trailer\): "
                           r"(0|[1-9][0-9]{0,2}(?:,[0-9]{3})*) *", lines[-1])
    if not header or not trailer or int(trailer[1].replace(",", "")) != len(lines) - 2:
        raise ValueError("Missing or inconsistent BSB header or record count")
    effective = datetime.strptime(header[1], "%d %b %Y").date()
    created = datetime.strptime(header[2], "%d %b %Y %H:%M:%S")
    if effective > today or created.date() > today:
        raise ValueError("Future BSB directory. Current listing unknown.")
    seen = set()
    result = None
    for line in lines[1:-1]:
        bsb, owner = line[:7], line[7:10]
        label, address = line[10:45].strip(), line[45:80].strip()
        locality, state = line[80:100].strip(), line[100:103].strip()
        postcode, flags = line[103:107], line[107:]
        if (bsb in seen or not re.fullmatch(r"[0-9]{3}-[0-9]{3}", bsb) or not re.fullmatch(r"[A-Z&]{3}", owner)
                or not all((label, address, locality)) or not re.fullmatch("[A-Z]{2,3}", state)
                or not re.fullmatch("[0-9]{4}", postcode) or not re.fullmatch("[P ][E ][H ][N ]", flags)
                or not flags.strip()):
            raise ValueError("Duplicate BSB or invalid directory fields")
        seen.add(bsb)
        if bsb == code:
            result = dict(bsb=bsb, owner_code=owner, bsb_name=label, address_or_reference=address,
                          locality=locality, state=state, postcode=postcode,
                          listed_streams={x: STREAMS[x] for x in flags if x != " "})
    if seen and result is None:
        raise InputError(f"BSB absent from the directory effective {effective}. Payment details unknown.")
    notice = NOTE
    if (today - effective).days > 35:
        notice += " Directory over 35 days old. Current listing unknown."
    if not seen:
        notice += " The directory lists no BSBs. Whether this BSB exists is unknown."
    results = [result] if result else []
    return results, dict(latest_data=effective.isoformat(), report_number=header[3],
                          created_zone_unknown=created.isoformat(), total=len(seen), returned=len(results),
                          complete_file=True, notice=notice)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("bsb", help="six digits with optional middle hyphen")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[0-9]{3}-?[0-9]{3}", args.bsb):
            raise InputError("Supply a BSB as six digits or XXX-XXX")
        code = args.bsb[:3] + "-" + args.bsb[-3:]
        raw, _, _ = nzfetch.fetch_bytes(BASE, timeout=15, max_bytes=4_000_000, allowed_hosts={HOST}, same_page=True)
        rows, notes = parse(raw.decode("utf-8-sig"), code, datetime.now(ZoneInfo("Australia/Sydney")).date())
        return result_envelope(rows, {**provenance(BASE, OWNER, licence=TERMS), **notes})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(BASE, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Sydney time zone data unavailable"
    except ValueError as exc:
        code, message = 6, f"Cannot verify BSB directory: {exc}"
    return error_envelope(code, message, provenance(BASE, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("AusPayNet | report {report_number} | effective {latest_data} | {returned} of {total} BSBs".format(**info))
        for row in data["results"]:
            print("{bsb} | {owner_code} | {bsb_name} | {address_or_reference} | {locality} {state} {postcode}".format(**row))
            print("Listed streams", ", ".join(f"{key} ({label})" for key, label in row["listed_streams"].items()))
        print(info["notice"])
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
