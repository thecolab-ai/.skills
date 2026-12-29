#!/usr/bin/env python3
"""Read metered and cleared NEM interconnector flows from NEMWeb."""
import html, re, unicodedata
import argparse
import csv
import io
import json
import math
import sys
import zipfile
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

INDEX = "https://nemweb.com.au/Reports/Current/DispatchIS_Reports/"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
LINKS = {
    "N-Q-MNSP1": ("Terranora", "NSW", "QLD"),
    "NSW1-QLD1": ("QNI", "NSW", "QLD"),
    "NSW1-SA1": ("EnergyConnect", "NSW", "SA"),
    "T-V-MNSP1": ("Basslink", "TAS", "VIC"),
    "V-S-MNSP1": ("Murraylink", "VIC", "SA"),
    "V-SA": ("Heywood", "VIC", "SA"),
    "VIC1-NSW1": ("Victoria to NSW", "VIC", "NSW"),
}
AEST = timezone(timedelta(hours=10))
FETCH = dict(timeout=10, allowed_hosts={"nemweb.com.au"}, max_bytes=1_000_000)
REPORT = re.compile(r"/Reports/CURRENT/DispatchIS_Reports/PUBLIC_DISPATCHIS_(\d{12})_(\d{16})\.zip", re.I)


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


def download(url):
    body, _, final = nzfetch.fetch_bytes(url, **FETCH)
    target = urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != "nemweb.com.au"
            or unquote(target.path).lower().removesuffix("/") != urlsplit(url).path.lower().removesuffix("/")):
        raise ValueError("Unexpected AEMO redirect")
    if target.query:
        raise ValueError("Unexpected query in source redirect")
    return body


def latest(html):
    if not html.rstrip().lower().endswith("</html>"):
        raise ValueError("Incomplete dispatch directory")
    links = re.findall(r'<a\s+href="([^"]+)"', html, re.I)
    if len(links) != len(re.findall(r"<a\b", html, re.I)) or re.search(
            r"<link\b[^>]*\brel\s*=\s*['\"]?(?:next|prev|previous)\b", html, re.I):
        raise ValueError("Unrecognised link or pagination in AEMO directory")
    reports = []
    for path in links:
        if path.upper() in ("/REPORTS/CURRENT", "/REPORTS/CURRENT/DISPATCHIS_REPORTS/DUPLICATE"):
            continue
        match = REPORT.fullmatch(path)
        if not match:
            raise ValueError("Unexpected link or pagination in dispatch directory")
        reports.append((*match.groups(), path))
    if not reports:
        raise ValueError("No AEMO dispatch reports listed")
    stamp, serial, path = max(reports)
    end = datetime.strptime(stamp, "%Y%m%d%H%M").replace(tzinfo=AEST)
    if end.minute % 5:
        raise ValueError("Invalid dispatch interval")
    return "https://nemweb.com.au" + path, end, serial


def unpack(body, url):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = archive.infolist()
        name = url.rsplit("/", 1)[1][:-4] + ".CSV"
        if len(files) != 1 or files[0].filename != name or files[0].file_size > 4_000_000:
            raise ValueError("Expected one matching dispatch CSV up to 4 MB")
        return archive.read(files[0]).decode("utf-8-sig")


def parse(text, end, serial):
    rows = list(csv.reader(io.StringIO(text), strict=True))
    if (not rows or rows[0][:5] != ["C", "NEMP.WORLD", "DISPATCHIS", "AEMO", "PUBLIC"]
            or rows[0][7:8] != [serial] or rows[-1] != ["C", "END OF REPORT", str(len(rows))]):
        raise ValueError("Wrong or incomplete AEMO dispatch report")
    header, records, seen, skipped = None, {}, set(), []
    for line, row in enumerate(rows[1:-1], 2):
        if len(row) < 4 or row[0] not in ("D", "I"):
            raise ValueError("Malformed dispatch report row")
        if row[1:3] != ["DISPATCH", "INTERCONNECTORRES"]:
            continue
        if row[0] == "I":
            if header or len(set(row[4:])) != len(row[4:]):
                raise ValueError("Duplicate interconnector header")
            required = {"SETTLEMENTDATE", "INTERCONNECTORID", "INTERVENTION", "RUNNO",
                        "METEREDMWFLOW", "MWFLOW", "MWLOSSES"}
            limits = {"EXPORTLIMIT", "IMPORTLIMIT"}.intersection(row[4:])
            if not required.issubset(row[4:]) or len(limits) == 1:
                raise ValueError("Missing interconnector columns")
            header = row
            continue
        if not header or header[3] != row[3]:
            raise ValueError("Missing or mismatched interconnector header")
        rec = dict(zip(header[4:], row[4:]))
        link = rec.get("INTERCONNECTORID") or f"line {line}"
        if (("INTERVENTION" in rec and rec["INTERVENTION"] != "0")
                or ("RUNNO" in rec and rec["RUNNO"] != "1")):
            raise ValueError("Multiple runs or intervention, ambiguous flow")
        if "SETTLEMENTDATE" in rec and rec["SETTLEMENTDATE"] != end.strftime("%Y/%m/%d %H:%M:%S"):
            raise ValueError("Dispatch interval differs from filename")
        if link in seen or link not in LINKS:
            if records.pop(link, None) is not None:
                skipped.append(link)
            skipped.append(link)
            continue
        seen.add(link)
        if len(row) != len(header):
            skipped.append(link)
            continue
        name, start, finish = LINKS[link]
        try:
            metered, cleared, losses = (mw(rec[k]) for k in ("METEREDMWFLOW", "MWFLOW", "MWLOSSES"))
        except ValueError:
            skipped.append(link)
            continue
        records[link] = dict(link=link, name=name, positive_direction=f"{start} to {finish}",
                             metered_mw=metered, metered_direction=direction(metered, start, finish),
                             cleared_mw=cleared, cleared_direction=direction(cleared, start, finish),
                             losses_at_cleared_flow_mw=losses, export_limit_mw=limit(rec.get("EXPORTLIMIT", "")),
                             import_limit_mw=limit(rec.get("IMPORTLIMIT", "")))
    if not records or (not skipped and set(records) != set(LINKS)):
        raise ValueError("Missing interconnector or changed link list")
    return [records[link] for link in LINKS if link in records], skipped


def mw(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Invalid MW value")
    return number


def limit(value):
    try:
        return mw(value)
    except ValueError:
        return None


def direction(value, start, finish):
    if not value:
        return "zero"
    return f"{start} to {finish}" if value > 0 else f"{finish} to {start}"


def link_id(value):
    query = plain(value).replace(" ", "")
    for key, (name, _, _) in LINKS.items():
        if query in (plain(key).replace(" ", ""), plain(name).replace(" ", "")):
            return key
    raise InputError("Use a known link ID: " + ", ".join(LINKS))


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--link", type=link_id, help="link ID or name (default all)")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-interconnector-flows: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        url, end, serial = latest(download(INDEX).decode("utf-8-sig"))
        body = download(url)
        records, skipped = parse(unpack(body, url), end, serial)
        selected = [r for r in records if args.link is None or r["link"] == args.link]
        if not selected:
            raise ValueError(f"No verified flow for {args.link}")
        age = now() - end
        if age < -timedelta(minutes=5):
            return fail(5, f"Future dispatch interval ending {end.isoformat()}")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}")
    except (ValueError, OverflowError, KeyError, csv.Error, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=end.isoformat())
    missing = sorted(LINKS.keys() - {row["link"] for row in records})
    meta.update(total=len(records) + len(skipped), returned=len(selected), complete=not skipped,
                skipped=len(skipped), skipped_rows=skipped, missing=missing)
    if skipped:
        meta["warning"] = (f"Partial report. Skipped {len(skipped)} rows: {', '.join(skipped)}. "
                           f"Unavailable: {', '.join(missing) or 'none'}.")
    if age > timedelta(minutes=10):
        meta["warning"] = "Stale report, over 10 minutes old. Current conditions unknown. " + meta.get("warning", "")
    if args.json:
        print(json.dumps(result_envelope(selected, meta), indent=2))
    else:
        if meta.get("warning"):
            print(meta["warning"])
        print(f"AEMO dispatch ending {end.isoformat()} (AEST), {len(selected)}/{meta['total']} rows")
        print("Signed MW. Positive direction in brackets. Metered at run start. Losses at cleared flow.")
        for r in selected:
            print(f"{r['link']} {r['name']} [{r['positive_direction']}] | "
                  f"metered {r['metered_mw']} ({r['metered_direction']}) | "
                  f"cleared {r['cleared_mw']} ({r['cleared_direction']}) | losses {r['losses_at_cleared_flow_mw']} | "
                  f"export limit {r['export_limit_mw'] if r['export_limit_mw'] is not None else 'unknown'} | "
                  f"import limit {r['import_limit_mw'] if r['import_limit_mw'] is not None else 'unknown'}")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
