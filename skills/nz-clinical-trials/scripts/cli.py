#!/usr/bin/env python3
"""Read New Zealand location records marked RECRUITING on ClinicalTrials.gov."""
import html
import argparse
from collections import Counter
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit
import time
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "clinicaltrials.gov"
VERSION = "https://clinicaltrials.gov/api/v2/version"
URL = ("https://clinicaltrials.gov/api/v2/studies?filter.advanced=AREA%5BLocationCountry%5D%22New%20Zealand%22"
       "&filter.overallStatus=RECRUITING&pageSize=1000&countTotal=true"
       "&fields=NCTId,BriefTitle,OverallStatus,LocationFacility,LocationCity,LocationStatus,LocationCountry,"
       "LastUpdatePostDate,StatusVerifiedDate,Condition,StudyType,Phase,LeadSponsorName&sort=LastUpdatePostDate:desc")
OWNER = "ClinicalTrials.gov, U.S. National Library of Medicine"
LICENCE = "ClinicalTrials.gov terms and conditions. International copyright and third-party rights may apply."
NOTE = ("Registry listings only. Actual recruitment and eligibility unknown. Dates refer to study records. "
        "Grouped by NZ city and facility label. Repeated labels can represent different sites.")
STATES = {"RECRUITING", "NOT_YET_RECRUITING", "ACTIVE_NOT_RECRUITING", "ENROLLING_BY_INVITATION",
          "COMPLETED", "TERMINATED", "SUSPENDED", "WITHDRAWN"}


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Invalid text")
    return value.strip()


def identifier(study):
    try:
        code = study["protocolSection"]["identificationModule"]["nctId"]
        if isinstance(code, str) and re.fullmatch("NCT[0-9]{8}", code):
            return code
    except (TypeError, KeyError):
        pass
    return None


def locations(items, code, city_filter, skipped):
    if not isinstance(items, list) or not items:
        raise ValueError
    grouped = {}
    local = False
    for pos, entry in enumerate(items, 1):
        try:
            if text(entry["country"]) != "New Zealand":
                continue
            local = True
            city = text(entry["city"])
            facility = text(entry["facility"]) if entry.get("facility") else None
            status = entry["status"]
            if status not in STATES:
                raise ValueError
            if not city_filter or city_filter == plain(city):
                grouped.setdefault((city, facility), []).append(status)
        except (KeyError, ValueError, TypeError, AttributeError):
            skipped.append(f"{code} location {pos}")
    if not local:
        raise ValueError
    return [dict(city=city, facility=facility, recruiting_rows=states.count("RECRUITING"),
                 other_statuses=sorted(set(states) - {"RECRUITING"}))
            for (city, facility), states in grouped.items() if "RECRUITING" in states]


def study_details(section, code, skipped):
    """Keep verified locations when an optional registry field is damaged."""
    details = dict(study_type=None, phases=None, lead_sponsor=None)
    design = section.get("designModule", {})
    if not isinstance(design, dict):
        skipped.append(f"{code} design")
    else:
        if "studyType" in design:
            try:
                details["study_type"] = text(design["studyType"])
            except ValueError:
                skipped.append(f"{code} study type")
        try:
            phases = design.get("phases", [])
            if not isinstance(phases, list):
                raise ValueError
            details["phases"] = [text(phase) for phase in phases] or None
        except ValueError:
            skipped.append(f"{code} phases")
    try:
        sponsor = section.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {})
        if not isinstance(sponsor, dict):
            raise ValueError
        if "name" in sponsor:
            details["lead_sponsor"] = text(sponsor["name"])
    except (AttributeError, ValueError):
        skipped.append(f"{code} lead sponsor")
    return details


def study_row(study, code, processed, city, query, skipped):
    section = study["protocolSection"]
    title = text(section["identificationModule"]["briefTitle"])
    conditions = section["conditionsModule"]["conditions"]
    if not isinstance(conditions, list) or not conditions:
        raise ValueError
    conditions = [text(x) for x in conditions]
    status = section["statusModule"]
    verified = text(status["statusVerifiedDate"])
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", verified):
        raise ValueError
    month = date.fromisoformat(verified + "-01")
    update = date.fromisoformat(text(status["lastUpdatePostDateStruct"]["date"]))
    if status["overallStatus"] != "RECRUITING" or month > processed or update > processed:
        raise ValueError
    sites = locations(section["contactsLocationsModule"]["locations"], code, city, skipped)
    term = plain(query)
    if not sites or not (term.replace(" ", "") in code.casefold() or
                         any(term in plain(value) for value in [title, *conditions])):
        return None
    age = (processed.year - month.year) * 12 + processed.month - month.month
    return dict(nct_id=code, url="https://clinicaltrials.gov/study/" + code, title=title, conditions=conditions,
                **study_details(section, code, skipped),
                last_update_posted=update.isoformat(), status_verified_month=verified,
                verification_at_least_12_months_old=age >= 12, locations=sites)


def parse(data, processed, city, query, meta):
    studies, total = data["studies"], data["totalCount"]
    if (type(total) is not int or not isinstance(studies, list) or not 0 <= total <= 1000
            or len(studies) != total or set(data) != {"studies", "totalCount"}):
        raise ValueError("Paged or incomplete registry response")
    ids = list(map(identifier, studies))
    counts = Counter(ids)
    rows, skipped = [], []
    for pos, (study, code) in enumerate(zip(studies, ids), 1):
        gaps = []
        try:
            if not code or counts[code] != 1:
                raise ValueError
            row = study_row(study, code, processed, city, query, gaps)
            skipped.extend(gaps)
            if row:
                rows.append(row)
        except (KeyError, ValueError, TypeError, AttributeError):
            skipped.append(f"Study {pos} ({code or 'unknown ID'})")
    meta.update(total_studies_scanned=total, returned=len(rows), paging_complete=True,
                skipped_count=len(skipped), skipped=skipped, partial=bool(skipped), note=NOTE)
    if not total:
        meta["note"] += " No studies listed. Recruitment unknown."
    elif not rows:
        if skipped:
            raise ValueError("No verifiable matches in incomplete records")
        raise Invalid("No matching NZ recruiting listings. Try a different city or study term.")
    return result_envelope(rows, meta)


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True,
                                      allowed_hosts=[HOST], timeout=25, max_bytes=12_000_000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True))
            != sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the requested page or filters")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--city", help="exact registry city or suburb")
    parser.add_argument("--search", help="text in title, condition or NCT identifier")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        for arg in (args.city, args.search):
            if arg is not None and not any(c.isalnum() for c in plain(arg)):
                raise Invalid("Enter a nonblank city or study term")
        stamp = text(fetch(VERSION)["dataTimestamp"])
        processed = datetime.fromisoformat(stamp.replace("Z", "+00:00")).date()
        age = (datetime.now(timezone.utc).date() - processed).days
        if age < 0:
            raise ValueError("Future registry processing date " + stamp)
        time.sleep(1)
        data = fetch(URL)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(version_url=VERSION, processing_timezone="as published, offset may be unspecified")
        result = parse(data, processed, plain((args.city or "").strip()), (args.search or "").strip(), meta)
        if age > 7:
            result["meta"]["note"] += " Processing date over seven days old. Recruitment information may be stale."
        return result
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Could not verify registry response ({exc})", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "processed", m["latest_data"], m["processing_timezone"], "retrieved", m["retrieved_at"])
        print(URL, VERSION, sep="\n")
        print(m["returned"], "matched studies of", m["total_studies_scanned"], "scanned.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["nct_id"], row["title"], row["url"])
            print("Study type", row["study_type"] or "unknown", "Phases", ", ".join(row["phases"] or ["unknown"]),
                  "Lead sponsor", row["lead_sponsor"] or "unknown", sep=" | ")
            print("Conditions", *row["conditions"], sep=" | ")
            print("Update posted", row["last_update_posted"], "status verified", row["status_verified_month"],
                  "(at least 12 calendar months old)" if row["verification_at_least_12_months_old"] else "")
            for site in row["locations"]:
                print(site["city"], site["facility"] or "facility unknown", "RECRUITING rows", site["recruiting_rows"],
                      "Other statuses for this label " + ", ".join(site["other_statuses"]) if site["other_statuses"] else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
