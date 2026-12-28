#!/usr/bin/env python3
"""Read one published NDIA plan budget or utilisation group."""
import argparse
from collections import Counter
import csv
from datetime import datetime
from functools import lru_cache
import html
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "dataresearch.ndis.gov.au"
ROOT = "https://" + HOST
PAGE = ROOT + "/datasets/participant-datasets"
OWNER = "National Disability Insurance Agency"
LICENCE = "© National Disability Insurance Scheme Agency 2013. Extract under CC BY 4.0 with exceptions."
BASE = ["RprtDt", "StateCd", "SrvcDstrctNm", "DsbltyGrpNm", "AgeBnd"]
DIMS = ("state", "district", "disability", "age")
HEADERS = {
    "budget": BASE + ["SuppClass", "AvgAnlsdCmtdSuppBdgt", "ActvPrtcpnt"],
    "utilisation": BASE + ["SILorSDA", "suppclass", "Utlstn"],
}
LABELS = {"budget": "Participant numbers and plan budgets data", "utilisation": "Utilisation of Plan budgets data"}
NOTES = {
    "budget": ("Active plans at report date. Average annualised committed support rounded to AUD 1,000. "
               "Low counts may be modified. Preserve < bounds. Blank budgets are suppressed. "
               "CSV includes some averages at 11 despite the rules describing suppression through 11."),
    "utilisation": ("Percentage of plan budget used. Six months of supports ending three months before "
                    "report date, with payments through report date. SIL or SDA indicates plans including "
                    "Supported Independent Living or Specialist Disability Accommodation."),
}


@lru_cache(maxsize=4096)
def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(url, limit):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, max_bytes=limit, timeout=30)
    require(final == url, "Unexpected plan data redirect")
    return body


def quarter_end(value):
    term = plain(value)
    if term == "latest":
        return None
    if not re.fullmatch(r"[0-9]{4} q[1-4]", term) or term.startswith("0000"):
        raise Invalid("Choose latest or a reporting quarter like 2026-Q2")
    month = 3 * int(term[-1])
    return datetime(int(term[:4]), month, 31 if month in (3, 12) else 30).date()


def release(page, mode, today, requested=None):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page and not re.search(r"""\srel\s*=\s*(?:['"](?:[^'"]*\s)?)?next(?=[\s'"/>])""", page, re.I),
            "Incomplete participant index")
    label = LABELS[mode]
    sections = [" ".join(html.unescape(s).split()) for s in
                re.findall(r'<div class="field field-name-field-wysiwyg">(.*?)</div>', page, re.S)]
    section, = [s for s in sections if f">{label} " in s and "(CSV " in s]
    stamp, = re.findall(r"Data current as at: ([^<]+)<", section)
    day = datetime.strptime(stamp.strip(), "%d %B %Y").date()
    require((day.month, day.day) in {(3, 31), (6, 30), (9, 30), (12, 31)} and
            day <= today, "Future or invalid quarter")
    if requested is not None and requested != day:
        if requested > day or label + requested.strftime(" %B %Y") not in section:
            raise Invalid(f"Quarter not listed for this dataset. Latest report ends {day}.")
        day = requested
    (path, size), = re.findall(r'<a href="(/media/[0-9]+/download\?attachment)"[^>]*>' + label +
                       day.strftime(" %B %Y") + r' \(CSV ([0-9.]+) ?MB\)</a>', section)
    return day, ROOT + path, float(size) * 1048576


@lru_cache(maxsize=1024)
def dimension(value):
    # The two releases spell this class differently.
    v = plain(value)
    if re.fullmatch(r"[0-9]+ [0-9]+", v):
        return v.replace(" ", " to ")
    return "capacity building" if v == "capacitybuilding" else v


def metrics(values, mode):
    if mode == "utilisation":
        rate, = values
        require(re.fullmatch(r"(?:[0-9]{1,2}|100)%", rate), "Unverified rate")
        return dict(utilisation_pct=int(rate[:-1]))
    amount, count = values
    require(re.fullmatch(r"<?[1-9][0-9]*", count) and int(count.lstrip("<")) >= 11, "Unexpected count")
    if amount == "" and count == "<11":
        return dict(active_participants=count, average_annualised_aud=None, suppressed=True)
    require(count != "<11" and re.fullmatch(r"(?:0|[1-9][0-9]{0,2}(?:,[0-9]{3})*,000)\.00", amount),
            "Unverified budget")
    return dict(active_participants=count, average_annualised_aud=int(amount[:-3].replace(",", "")),
                suppressed=False)


def extract(raw, mode, day, filters):
    require(raw.endswith(b"\n"), "Unterminated export")
    stream = io.StringIO(raw.decode("utf-8-sig"), newline="")
    require(next(csv.reader(stream, strict=True), None) == HEADERS[mode], "Changed plan columns")
    use = mode == "utilisation"
    dimensions = DIMS + (("sil_or_sda",) if use else ()) + ("support",)
    wanted = tuple(dimension(filters[k]) for k in dimensions)
    stamp = day.strftime("%d%b%Y").upper()
    # These exports put three national support subtotals after the overall row.
    trailer = ["ALL"]
    if stamp in {"30JUN2025", "31DEC2025"}:
        trailer.extend(("CapacityBuilding", "Capital", "Core"))
    national = []
    total = grand = skipped = blanks = 0
    selected, examples, mirrored = [], [], Counter()
    for line, record in enumerate(stream, 2):
        total += 1
        row = group = []
        try:
            # NDIA publishes one record per line, even when a label contains a comma.
            row = next(csv.reader([record], strict=True))
            group = row[1:1+len(dimensions)]
            require(row and row[0] == stamp, "Wrong or missing reporting date")
            if use and len(row) == 8 and group[2] == "":
                group[2] = "(blank)"
                blanks += 1
            require(len(row) == 8 and all(v.strip() and v.isprintable() for v in group), "Invalid group")
            require(dimension(group[-1]) in {"all", "capacity building", "capital", "core", "missing"}
                    or (use and group[-1] == "SuppClass_Missing"),
                    "Changed support class")
            if use:
                require(group[-2] in {"ALL", "Yes", "No"}, "Changed SIL or SDA")
            figures = metrics(row[1+len(group):], mode)
        except (ValueError, csv.Error) as exc:
            skipped += 1
            if len(examples) < 10:
                examples.append(dict(line=line, labels=group, reason=str(exc)))
            continue
        if all(v == "ALL" for v in group):
            grand += 1
        if not use and group[:4] == ["ALL"] * 4:
            national.append((line, group[-1]))
        if use and group[1] not in {"ALL", "Other"}:
            # Named districts occur twice, with a state and with StateCd ALL.
            mirrored[tuple(row[2:])] += 1 if group[0] == "ALL" else -1
        if tuple(map(dimension, group)) == wanted:
            selected.append(dict(line=line, **dict(zip(dimensions, group)), **figures))
    require(grand == 1 and total > skipped, "Missing or ambiguous national row")
    if use:
        unmatched = sum(abs(v) for v in mirrored.values())
        require(unmatched <= skipped, "Incomplete district pairs")
    else:
        expected = list(enumerate(trailer, total + 2 - len(trailer)))
        require(national[-len(trailer):] == expected, "Missing national trailer")
    return selected, dict(total=total, returned=len(selected), partial=bool(skipped),
                          skipped_count=skipped, blank_disability_rows=blanks, first_skips=examples, repeated_match=len(selected) > 1,
                          paging_complete=True)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("measure", metavar="budget|utilisation", choices=HEADERS)
    for name in (*DIMS, "support", "sil-or-sda"):
        parser.add_argument("--" + name, default="ALL", help="Exact published label, defaults to ALL")
    parser.add_argument("--quarter", default="latest", help="Listed reporting quarter, e.g. 2026-Q2 (default latest)")
    parser.add_argument("--json", action="store_true")
    meta = provenance(PAGE, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        requested = quarter_end(args.quarter)
        mode = args.measure
        filters = {k: getattr(args, k) for k in (*DIMS, "support", "sil_or_sda")}
        if any(not plain(v) or not plain(v).isprintable() for v in filters.values()):
            raise Invalid("Enter nonempty published labels")
        if mode == "budget" and dimension(filters.pop("sil_or_sda")) != "all":
            raise Invalid("SIL or SDA is only reported for utilisation")
        if dimension(args.sil_or_sda) not in {"yes", "no", "all"}:
            raise Invalid("Use Yes, No or ALL for SIL or SDA")
        zone = ZoneInfo("Australia/Sydney")
        page = read(PAGE, 2000000).decode("utf-8")
        today = datetime.now(zone).date()
        day, url, size = release(page, mode, today, requested)
        meta.update(source_url=url, latest_data=day.isoformat(), measure=mode, filters=filters)
        blob = read(url, 16000000)
        require(abs(len(blob) - size) <= size * 0.03, "Unexpected export size")
        rows, info = extract(blob, mode, day, filters)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=day.isoformat())
        meta.update(info, filters=filters, measure=mode, index_url=PAGE, note=NOTES[mode] +
                    " Residence and primary disability. No independent row count. Missing groups unknown.")
        if requested is None and (today - day).days > 183:
            meta["note"] += " Latest quarter is over 183 days old. A newer release may exist."
        if not rows and info["skipped_count"]:
            return error_envelope(6, "Skipped records may match the filters", meta)
        if not rows:
            return error_envelope(2, "No readable row matches these exact labels. Check skips and ALL subtotals.", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, csv.Error):
        return error_envelope(6, "Incomplete or changed NDIA plan data", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], m.get("first_skips", []), file=sys.stderr)
    else:
        print(m["licence"], m["source_url"], "Report", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["note"])
        print(m["returned"], "of", m["total"], "source rows")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "first examples", m["first_skips"])
        if m["repeated_match"]:
            print("Repeated labels. Keep these records separate.")
        for row in doc["results"]:
            print(" | ".join(f"{key}={value if value is not None else 'suppressed'}" for key, value in row.items()))
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
