#!/usr/bin/env python3
"""Find Australian Renewable Energy Agency projects and published funding."""
import unicodedata
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE = "https://arena.gov.au/projects/"
API = "https://arena.gov.au/wp-json/wp/v2/projects"
OWNER = "Australian Renewable Energy Agency"
LICENCE = "CC BY 2.5 Australia except where noted. Filtered, dates and labels reformatted."
FIELDS = ("id,link,title.rendered,modified_gmt,state,technology_label,acf.arena_funding_provided,"
          "acf.total_project_value,acf.lead_organisation,acf.start_date,acf.end_date,acf.primary_location")
STATES = {"act": "australian capital territory", "nsw": "new south wales",
          "nt": "northern territory", "qld": "queensland", "sa": "south australia",
          "tas": "tasmania", "vic": "victoria", "wa": "western australia"}
SIZE = 100
NOTE = ("Published project records only. The site banner count may differ. Amounts are API values "
        "in AUD, not payments. Missing fields and current project status are unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def request_key(url):
    """Allow a canonical slash and equivalent query encoding or ordering."""
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True, errors="strict")
    return (parts.scheme, parts.netloc.lower().removesuffix(":443"),
            parts.path.removesuffix("/"), sorted(query))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(query):
    url = API + "?" + query
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"arena.gov.au"}, timeout=15,
                                        max_bytes=500_000, accept="application/json,*/*", expect_json=True)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested project page")
    return json.loads(raw.decode("utf-8"))


def records():
    # Check the final ID independently
    # so a short page or an exact multiple of the page size is unambiguous.
    boundary = fetch("per_page=1&orderby=id&order=asc&_fields=id")
    if not isinstance(boundary, list) or len(boundary) != 1:
        raise ValueError("Missing oldest project")
    oldest = boundary[0].get("id") if isinstance(boundary[0], dict) else None
    if type(oldest) is not int or oldest < 1:
        raise ValueError("Invalid oldest ID")
    items, unidentified = [], []
    previous = None
    for page in range(1, 21):
        chunk = fetch(f"per_page={SIZE}&orderby=id&order=desc&_fields={FIELDS}&page={page}")
        if not isinstance(chunk, list) or not 1 <= len(chunk) <= SIZE:
            raise ValueError("Missing or invalid project page")
        for pos, item in enumerate(chunk, 1):
            if previous == oldest:
                raise ValueError("Unexpected rows after oldest project")
            ident = item.get("id") if isinstance(item, dict) else None
            if type(ident) is not int or ident < 1:
                unidentified.append(f"page {page} row {pos}")
                continue
            if ident < oldest or (previous is not None and ident >= previous):
                raise ValueError("Repeated or unordered project IDs")
            previous = ident
            items.append(item)
        if previous == oldest:
            return items, page, unidentified
        if len(chunk) != SIZE:
            raise ValueError("Short page before the oldest project")
    raise ValueError("More than 20 project pages")


def label(raw):
    if raw is None:
        return None
    value = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())
    if "\ufffd" in value:
        raise ValueError("Unreadable text")
    return value or None


def location_name(location):
    """Keep the original project fields usable if this optional label is damaged."""
    name = location.get("name") if isinstance(location, dict) else None
    if not isinstance(name, str):
        return None
    try:
        return label(name)
    except ValueError:
        return None


def day(raw):
    if raw in (None, ""):
        return None
    if not re.fullmatch(r"[0-9]{8}", raw):
        raise ValueError("Invalid project date")
    return datetime.strptime(raw, "%Y%m%d").date().isoformat()


def project(item, now):
    title = label(item["title"]["rendered"])
    if not title or not re.fullmatch(re.escape(SOURCE) + r"[A-Za-z0-9_-]+/", item["link"]):
        raise ValueError("Invalid project title or URL")
    stamp = datetime.strptime(item["modified_gmt"], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    if stamp > now:
        raise ValueError("Future modification date")
    fields = item["acf"]
    funding, value = fields["arena_funding_provided"], fields["total_project_value"]
    if not all(re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", amount) for amount in (funding, value)):
        raise ValueError("Unrecognised funding or project value")
    start, end = day(fields.get("start_date")), day(fields.get("end_date"))
    if start and end and end < start:
        raise ValueError("Reversed dates")
    state = label(item.get("state"))
    return dict(id=item["id"], title=title, lead=label(fields.get("lead_organisation")),
                state=state.replace("-", " ") if state else None, technology=label(item.get("technology_label")),
                primary_location=location_name(fields.get("primary_location")),
                arena_funding_aud=funding, total_project_value_aud=value, start_date=start, end_date=end,
                warning="Published funding exceeds total project value." if Decimal(funding) > Decimal(value) else None,
                modified_utc=item["modified_gmt"] + "Z", url=item["link"])


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("search", nargs="?", help="substring of title, lead organisation, technology or state")
    parser.add_argument("--state", help="exact API state or territory label, e.g. WA or New South Wales")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        state = plain(args.state)
        state = STATES.get(state, state)
        if args.state is not None and state not in (*STATES.values(), "national", "australia wide"):
            raise Invalid("Enter an Australian state or territory, National or Australia-wide")
        if not term and (args.search is not None or not state):
            raise Invalid("Supply non-blank search text or --state")
        items, pages, unidentified = records()
        now = now or datetime.now(timezone.utc)
        rows, skipped = [], []
        for item in items:
            try:
                rows.append(project(item, now))
            except (TypeError, KeyError, ValueError, AttributeError):
                skipped.append(item["id"])
        if not rows or any(not any(r[k] for r in rows) for k in ("lead", "state", "technology", "start_date", "end_date")):
            raise ValueError("Missing project fields across the catalogue")
        matches = [r for r in rows if (not state or plain(r["state"]) == state)
                   and (not term or any(term in plain(r[k]) for k in ("title", "lead", "state", "technology")))]
        latest = max(r["modified_utc"] for r in rows)
        age = now - datetime.fromisoformat(latest.replace("Z", "+00:00"))
        meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=latest)
        count = len(skipped) + len(unidentified)
        meta.update(api=API, pages=pages, paging_complete=True, total=len(items) + len(unidentified),
                    returned=len(matches), state_filter=state or None, skipped_ids=skipped,
                    skipped_positions=unidentified, skipped_count=count, partial=bool(count),
                    note=NOTE + (" Catalogue may be stale. No edits in 90 days." if age.days > 90 else ""))
        if not matches:
            return error_envelope(6 if count else 2, "No verified match in partial catalogue" if count
                                  else "No matching ARENA project", meta)
        return result_envelope(matches, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(SOURCE, OWNER), retry_after=exc.retry_after)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify ARENA catalogue: {exc}", provenance(SOURCE, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped_ids", []), *m.get("skipped_positions", []), file=sys.stderr)
    else:
        print(OWNER, SOURCE, LICENCE, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "projects | all", m["pages"], "pages | latest edit", m["latest_data"])
        print(m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "projects:", *m["skipped_ids"], *m["skipped_positions"])
        for row in data["results"]:
            print(*(row[k] or "unknown" for k in ("title", "lead", "technology", "state")), sep=" | ")
            print("Primary location", row["primary_location"] or "unknown")
            print("ARENA AUD", row["arena_funding_aud"], "| total project AUD", row["total_project_value_aud"])
            print("Start", row["start_date"] or "unknown", "end", row["end_date"] or "unknown",
                  "modified", row["modified_utc"], row["url"])
            if row["warning"]:
                print(row["warning"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
