#!/usr/bin/env python3
"""Read the public NZ earthquake-prone buildings register."""
import argparse
import json
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://epbr.building.govt.nz/"
OWNER = "Ministry of Business, Innovation and Employment"
ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
WARNINGS = [
    "Register records only. Inclusion or absence cannot establish safety or current legal status.",
    "MBIE's register homepage (December 2026) says Auckland buildings are no longer classified "
    "as EPBs and entries are being removed. Auckland notices may be obsolete.",
    "The register gives no overall update date. Notice dates and deadlines may be historical.",
]


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search", help="Find building records", allow_abbrev=False)
    fields = search.add_mutually_exclusive_group(required=True)
    for field in ("address", "suburb", "city"):
        fields.add_argument("--" + field)
    notice = commands.add_parser("notice", help="Read one building record", allow_abbrev=False)
    notice.add_argument("building_id", help="UUID from search")
    for sub in (search, notice):
        sub.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "notice":
        building_id = args.building_id.lower()
        if not ID.fullmatch(building_id):
            raise Invalid("Use the building UUID from search.")
        return "building-views/", {"id": building_id}
    for field in ("address", "suburb", "city"):
        value = getattr(args, field)
        if value is not None:
            value = " ".join(value.split())
            if not 3 <= len(value) <= 150 or not any(c.isalpha() for c in value) or "%" in value or "*" in value:
                raise Invalid("Use 3 to 150 characters including a letter, without wildcards.")
            return "results/", {field: value}


class Search(HTMLParser):
    def __init__(self, query):
        super().__init__()
        self.query = query
        self.rows = []
        self.ids = set()
        self.headings = []
        self.card = None
        self.heading = False
        self.confirmed = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "next" in (a.get("rel") or "").split() or "pagination" in (a.get("class") or "").split():
            raise ValueError("Unexpected pagination. Narrow the search.")
        if tag == "h2":
            self.heading = True
            self.headings.append("")
        if tag == "button" and "data-hide-remediated" in a:
            if a["data-hide-remediated"] != "1" or a.get("data-rating") != "" or any(
                a.get("data-" + key) != value for key, value in self.query.items()
            ):
                raise ValueError("Register did not confirm the requested filters.")
            self.confirmed = True
        if tag == "a" and "data-building-id" in a:
            key = a["data-building-id"] or ""
            if (self.card is not None or not ID.fullmatch(key) or key in self.ids
                    or a.get("href") != "/building-views?id=" + key):
                raise ValueError("Invalid or duplicate building link.")
            self.ids.add(key)
            self.card = {"building_id": key, "url": ROOT + "building-views/?id=" + key}
            self.parts = []

    def handle_data(self, data):
        if self.heading:
            self.headings[-1] += data
        elif self.card is not None and data.strip():
            self.parts.append(" ".join(data.split()))

    def handle_endtag(self, tag):
        if tag == "h2":
            self.heading = False
        if tag == "a" and self.card is not None:
            if self.parts[2:] == ["No image"]:
                self.parts.pop()
            if len(self.parts) != 2:
                raise ValueError("Missing or changed building name or address.")
            self.card.update(name=self.parts[0], address=self.parts[1])
            self.rows.append(self.card)
            self.card = None

    def results(self):
        titles = [s.strip() for s in self.headings]
        if "No buildings in the register match your search criteria." in titles and not self.ids:
            raise Invalid("No matching register entries with possible remediations hidden. Safety and status unknown.")
        counts = [int(s.split()[0]) for s in titles if re.fullmatch(r"\d+ matching results", s)]
        if not self.confirmed or not self.rows or counts != [len(self.rows)] or self.card is not None:
            raise ValueError("Incomplete register results or changed search page.")
        if len(self.rows) >= 500:
            raise Invalid("Too many results to verify completeness. Narrow the search.")
        return self.rows


TEXT = {
    "taid_name": "territorial_authority", "tareference": "authority_reference",
    "epbregisternoticeid": "notice_id", "noticetypeid_name": "notice_type",
    "earthquakeratingid_name": "earthquake_rating",
}
DATES = {
    "dateofnotice": "notice_date",
    "datefirstdeterminedasearthquakeprone": "first_determined",
    "deadlineforcompletingseismicwork": "seismic_work_deadline",
    "deadlineforcompletingworktoprioritypart": "priority_part_deadline",
    "exemptionnoticeissueddate": "exemption_issued",
    "exemptionnoticerevocationdate": "exemption_revoked",
}
OPTIONS = {"extensionstatuscode": "extension_status", "reasonnolongerepbcode": "removal_reason"}


def register_date(value, behaviour):
    if not value:
        return None
    # Power Pages has two date encodings, with seven fractional digits.
    stamp = datetime.fromisoformat(re.sub(r"\.\d+", "", value).replace("Z", "+00:00"))
    if behaviour == "TimeZoneIndependent" and stamp.tzinfo is None:
        return stamp.date().isoformat()
    if behaviour == "UserLocal" and stamp.tzinfo:
        return stamp.astimezone(NZ).date().isoformat()
    raise ValueError("Unknown register date encoding.")


class Notice(HTMLParser):
    def __init__(self, query):
        super().__init__()
        self.key = query["id"]
        self.row = {}
        self.select = self.capture = None

    def put(self, field, value):
        if field in self.row:
            raise ValueError("Repeated register field.")
        self.row[field] = (value or "").strip() or None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        field = (a.get("id") or "").removeprefix("mbie_")
        if tag == "button" and "data-epbr-export-building-pdf" in a:
            self.put("building_id", a.get("data-entity-id"))
        elif tag == "input" and a.get("type") == "text":
            if field in TEXT:
                self.put(TEXT[field], a.get("value"))
            if field in DATES and a.get("data-type") == "date":
                self.put(DATES[field], register_date(a.get("value"), a.get("data-behavior")))
        elif tag == "textarea" and field == "address":
            self.capture = "address"
            self.content = ""
        elif tag == "select":
            self.select = OPTIONS.get(field)
        elif tag == "option" and self.select and "selected" in a:
            self.capture = self.select
            self.content = ""

    def handle_data(self, data):
        if self.capture:
            self.content += data

    def handle_endtag(self, tag):
        if tag == "select":
            self.select = None
        if tag in ("textarea", "option") and self.capture:
            self.put(self.capture, self.content)
            self.capture = None

    def results(self):
        required = {"address", *TEXT.values(), *DATES.values(), *OPTIONS.values()}
        if (self.row.get("building_id") != self.key or required - self.row.keys()
                or not all(self.row[k] for k in ("address", "territorial_authority", "notice_id", "notice_date"))):
            raise ValueError("Missing or incomplete notice. Check the building ID on the register.")
        return [self.row]


def run(argv):
    url = ROOT
    try:
        path, query = arguments(argv)
        url += path + "?" + urlencode(query)
        body, _, final = nzfetch.fetch_bytes(url, timeout=10, allowed_hosts={"epbr.building.govt.nz"},
                                            max_bytes=4_000_000)
        if final != url or b"</html>" not in body.lower():
            raise ValueError("Unexpected redirect or truncated register page.")
        search = path == "results/"
        parser = Search(query) if search else Notice(query)
        parser.feed(body.decode("utf-8"))
        parser.close()
        rows = parser.results()
        meta = provenance(url, OWNER, licence="Crown copyright. See MBIE copyright page for scope.")
        meta.update(total=len(rows), paging_complete=True, warnings=WARNINGS.copy())
        if search:
            meta["warnings"].append("Search hides buildings which may have been remediated. "
                                    "Check the primary address and use notice for dates and ratings.")
        else:
            meta["date_basis"] = "NZ calendar dates (Pacific/Auckland)"
            if rows[0]["removal_reason"]:
                meta["warnings"].append("A reason for removal is recorded.")
        return result_envelope(rows, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, OverflowError) as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6, str(exc), provenance(url, OWNER))


def main(argv):
    output = run(argv)
    error = output.get("error")
    if "--json" in argv:
        print(json.dumps(output, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = output["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(*meta["warnings"], sep="\n")
        print(f"{meta['total']} record(s), complete for this search. Dates in NZ local time.")
        for row in output["results"]:
            print()
            for field, value in row.items():
                print(f"{field.replace('_', ' ')}: {value or 'unknown'}")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
