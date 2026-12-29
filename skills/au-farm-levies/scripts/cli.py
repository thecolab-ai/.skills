#!/usr/bin/env python3
"""Read DAFF's full Australian levy and export charge tables."""
import argparse
import html
import unicodedata
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.agriculture.gov.au"
URL = (f"https://{HOST}/agriculture-land/farm-food-drought/levies/rates/all-rates-tables")
OWNER = "Department of Agriculture, Fisheries and Forestry"
LICENCE = "© Department of Agriculture, Fisheries and Forestry. CC BY 4.0 unless otherwise stated."
NOTE = ("Published rates in AUD, Australian cents or percentages as printed. Includes dated "
        "alternatives. Applicability, exemptions and current legal effect unknown.")
GROUPS = ("Animal products", "Animal slaughter", "Chickens and eggs", "Field crops",
          "Fisheries", "Forestry", "Horticulture", "Live animals", "Wine")
ACTIVITIES = {"Biosecurity activity", "Biosecurity response", "Marketing", "General",
              "National residue testing", "Research and development", "White Spot Disease Repayment"}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def words(element):
    pieces = []
    for run in element.iter(W + "r"):
        position = run.find(f"{W}rPr/{W}vertAlign")
        for child in run:
            if child.tag == W + "t":
                part = child.text or ""
                if position is not None:
                    if position.get(W + "val") != "superscript" or part not in ("2", "3"):
                        raise ValueError("Unexpected unit or footnote")
                    part = {"2": "²", "3": "³"}[part]
                pieces.append(part)
            elif child.tag in (W + "br", W + "tab"):
                pieces.append(" ")
            elif child.tag not in (W + "lastRenderedPageBreak", W + "rPr"):
                raise ValueError("Unexpected formatting in rate document")
    return " ".join("".join(pieces).split())


def read_table(table, group, skipped):
    rows = table.findall(W + "tr")
    if len(rows) < 2:
        raise ValueError(f"No rates for {group}")
    headers = [words(c) for c in rows[0].findall(W + "tc")]
    labels = headers[2:-1]
    if (headers[:2] != ["Levy/export charge type", "Product"]
            or headers[-1] != "Total levy/export charge rate"
            or "Research and development" not in labels
            or not set(labels) <= ACTIVITIES or len(set(labels)) != len(labels)):
        raise ValueError(f"Changed headings for {group}")
    seen = {}
    for number, element in enumerate(rows[1:], 2):
        label = f"{group} row {number}"
        try:
            row = [words(c) for c in element.findall(W + "tc")]
        except ValueError as exc:
            skipped.append(f"{label} ({exc})")
            continue
        key = tuple(row[:2])
        label += " " + " / ".join(key)
        if len(row) != len(headers) or not all(row) or not re.search(r"\d", row[-1]):
            skipped.append(f"{label} (incomplete)")
            continue
        if key in seen:
            previous, original = seen[key]
            if previous is not None and previous != row:
                skipped.append(f"{original} (conflicting rates)")
                seen[key] = (None, original)
            skipped.append(f"{label} (repeated rate)")
            continue
        seen[key] = (row, label)
    for row, _ in seen.values():
        if row:
            yield dict(group=group, charge_type=row[0], product=row[1], rate=row[-1],
                       components=dict(zip(labels, row[2:-1])))


def parse(raw, now, skipped):
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        if sum(x.file_size for x in archive.infolist()) > 15_000_000:
            raise ValueError("Oversized Word document")
        core = ET.fromstring(archive.read("docProps/core.xml"))
        stamp = core.findtext("{*}modified", "")
        modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if modified.tzinfo is None or modified > now + timedelta(hours=1):
            raise ValueError("Missing or future modification time")
        body = ET.fromstring(archive.read("word/document.xml")).find(W + "body")
    if body is None or any(body.find(".//" + W + k) is not None for k in ("vMerge", "del", "ins")):
        raise ValueError("Missing, vertically merged or revised rate tables")
    heading = ""
    groups, rows = [], []
    for block in body:
        if block.tag == W + "p":
            heading = words(block) or heading
        elif block.tag == W + "tbl":
            groups.append(heading)
            rows.extend(read_table(block, heading, skipped))
    if tuple(groups) != GROUPS or heading != "n/a Not applicable.":
        raise ValueError("Missing or changed rate tables or notes")
    if not rows:
        raise ValueError(f"No readable rates. Skipped {len(skipped)}: " + " | ".join(skipped))
    return rows, stamp, heading


def download(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=12, max_bytes=2_000_000)
    if final != url:
        raise ValueError("Unexpected redirect for DAFF rates")
    return body


def search_words(text):
    # Keep band boundaries whole, including currency amounts and thousands.
    return [word.replace(",", "") for word in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?|\w+", text)]


def matches(row, term):
    fields = [plain(row[k]) for k in ("product", "charge_type", "group")]
    if any(term in field for field in fields):
        return True
    # DAFF often puts the product after the transaction, e.g. Grain levy (wheat).
    tokens = search_words(term)
    words = search_words(" ".join(fields))
    return len(tokens) > 1 and all(
        t in words if t[0].isdigit() else any(word.startswith(t) for word in words)
        for t in tokens)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Words in the group, product or charge type")
    parser.add_argument("--json", action="store_true", help="Print machine-readable results")
    url = URL
    try:
        args = parser.parse_args(argv)
        term = plain(args.search or "")
        if args.search is not None and not any(c.isalnum() for c in term):
            raise InputError("Supply search words or omit --search")
        page = download(URL).decode("utf-8")
        links = re.findall(r'href="(/sites/default/files/documents/[\w-]*levy[\w-]*rates[\w-]*\.docx)"', page)
        if len(links) != 1 or "</html>" not in page or "All levy and export charge rates tables" not in page:
            raise ValueError("Missing or ambiguous full breakdown document")
        url = f"https://{HOST}" + links[0]
        skipped = []
        rows, stamp, note = parse(download(url), datetime.now(timezone.utc), skipped)
        selected = [r for r in rows if matches(r, term)]
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        if skipped:
            warning = f"Skipped {len(skipped)} rates: " + " | ".join(skipped)
            meta.update(partial=True, skipped=len(skipped), warning=warning)
            if not selected:
                return error_envelope(6, "Incomplete rate document. " + warning, meta)
        if not selected:
            raise InputError("No matching levy or export charge in the published tables")
        meta.update(landing_page=URL, total=len(rows), matched=len(selected), paging_complete=True,
                    data_date_type="Word document modified", table_note=note, scope=NOTE)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, zipfile.BadZipFile, ET.ParseError, zlib.error, EOFError, RuntimeError) as exc:
        return error_envelope(6, f"Cannot verify rate document: {exc}", provenance(url, OWNER))


def main():
    data = run(sys.argv[1:])
    meta = data["meta"]
    if "--json" in sys.argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['matched']} of {meta['total']} rows in the full document")
        if meta.get("warning"):
            print(meta["warning"])
        print(NOTE, meta["table_note"])
        for row in data["results"]:
            print(row["group"], row["charge_type"], row["product"], row["rate"], sep=" | ")
            for label, amount in row["components"].items():
                print("  ", label, "—", amount)
        print("Document modified", meta["latest_data"], "Retrieved", meta["retrieved_at"])
        print(meta["source_url"])
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
