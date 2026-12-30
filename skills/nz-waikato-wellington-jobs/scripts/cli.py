#!/usr/bin/env python3
"""Read publicly listed university vacancies from two NZ careers boards."""
import html
import argparse
from collections import Counter
from datetime import date, datetime
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

SITES = {
    "waikato": ("University of Waikato", "elhs.fa.ap1.oraclecloud.com", "CX"),
    "wellington": ("Victoria University of Wellington", "ejye.fa.ap1.oraclecloud.com", "CX_1"),
}
LIMIT = 25
NOTE = ("Board posting dates have no stated time zone. Detail timestamps are converted to Pacific/Auckland. "
        "Posting ends may differ from application deadlines. Availability and missing fields are unknown. "
        "Check the linked advertisement.")


def read_source(url, host):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={host}, max_bytes=1500000, timeout=16,
        accept="application/json,*/*", expect_json=True)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or sorted(parse_qsl(landed.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Unexpected destination or changed request parameters")
    return json.loads(body.decode("utf-8", "replace"))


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


def text(value):
    if not isinstance(value, str) or "\ufffd" in value or not value.strip():
        raise ValueError("Missing or damaged text")
    return value.strip()


def api(host, query):
    url = f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisition{query}"
    response = read_source(url, host)
    if (response["hasMore"] is not False or type(response["count"]) is not int or response["count"] != 1
            or type(response["offset"]) is not int or response["offset"] != 0
            or not isinstance(response["items"], list) or response.get("error") or response.get("errors")
            or any(link.get("rel") == "next" for link in response.get("links", []) if isinstance(link, dict))):
        raise ValueError("Unexpected response count or paging")
    item, = response["items"]
    return item


def listings(host, site):
    rows = []
    total = None
    while total is None or len(rows) < total:
        offset = len(rows)
        page = api(host, "s?onlyData=true&expand=requisitionList&finder=findReqs;"
                   f"siteNumber={site},limit={LIMIT},offset={offset}")
        batch = page["requisitionList"]
        count = page["TotalJobsCount"]
        if (type(count) is not int or not 0 <= count <= 500 or page["SiteNumber"] != site
                or type(page["Offset"]) is not int or page["Offset"] != offset or page["Limit"] != LIMIT
                or page.get("Keyword") or page.get("error") or page.get("errors")
                or (count == 0 and any(v for k, v in page.items() if k.endswith("Facet")))
                or (total is not None and count != total) or not isinstance(batch, list)
                or len(batch) != min(LIMIT, count - offset)):
            raise ValueError("Unexpected site or changed totals. Retry this listing.")
        total = count
        rows.extend(batch)
    return rows


def optional_text(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return " ".join(text(value).split())


def summary(value):
    brief = optional_text(value)
    if not brief:
        return None
    # Keep contact details out of the short public preview.
    brief = optional_text(html.unescape(brief))
    if not brief:
        return None
    return re.sub(r"\S+@\S+|(?<!\d)(?:\+?64|0)(?:[ ()\u2010-\u2015-]*\d){8,10}\b",
                  "[contact omitted]", brief)


def vacancy(item, base, today):
    job_id = text(item["Id"])
    posted = date.fromisoformat(item["PostedDate"])
    end = date.fromisoformat(item["PostingEndDate"]) if item.get("PostingEndDate") else None
    if not re.fullmatch(r"[0-9]+", job_id) or posted > today or (end and end < max(today, posted)):
        raise ValueError("Invalid job number or out-of-period posting")
    return dict(job_id=job_id, title=text(item["Title"]), location=text(item["PrimaryLocation"]),
                posted=posted.isoformat(), posting_end_date=end.isoformat() if end else None,
                url=f"{base}/job/{job_id}")


def local(value):
    stamp = datetime.fromisoformat(text(value).replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Unknown timestamp zone")
    return stamp.astimezone(NZ)


def detail(row, host, site, now):
    job = api(host, f"Details?onlyData=true&finder=ById;Id={row['job_id']},siteNumber={site}")
    if (job["Id"] != row["job_id"] or text(job["Title"]) != row["title"]
            or text(job["PrimaryLocation"]) != row["location"]):
        raise ValueError("Vacancy changed between list and detail")
    start = local(job["ExternalPostedStartDate"])
    end = local(job["ExternalPostedEndDate"]) if job.get("ExternalPostedEndDate") else None
    if start > now or (end and end < now):
        raise ValueError("Outside published posting times")
    row.update(posted_at_nz=start.isoformat(), posting_ends_at_nz=end.isoformat() if end else None)
    for k, field in (("schedule", "JobSchedule"), ("position_type", "RequisitionType"),
                     ("workplace", "WorkplaceType")):
        row[k] = text(job[field]) if job.get(field) else None


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("university", choices=SITES)
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--find", help="Title or location fragment")
    filters.add_argument("--keyword", help="Fragment in title, primary location, summary or workplace")
    filters.add_argument("--id", help="Listed vacancy number for detail")
    parser.add_argument("--json", action="store_true")
    owner, host, site = SITES["waikato"]
    base = f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}"
    meta = provenance(base + "/jobs", owner)
    try:
        args = parser.parse_args(argv)
        owner, host, site = SITES[args.university]
        base = f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}"
        meta = provenance(base + "/jobs", owner, licence=f"© {owner}. No open feed licence identified.")
        if args.id is not None and not re.fullmatch(r"[0-9]+", args.id):
            raise Invalid("Use the numeric job ID from this university's listings")
        query = plain(args.find or args.keyword)
        if (args.find is not None or args.keyword is not None) and not query:
            raise Invalid("Use a nonblank search fragment")
        raw = listings(host, site)
        now = now or datetime.now(NZ)
        ids = Counter(str(r.get("Id", "")).strip() for r in raw if isinstance(r, dict))
        rows, skipped, field_issues = [], [], []
        for pos, item in enumerate(raw, 1):
            try:
                row = vacancy(item, base, now.date())
                if ids[row["job_id"]] > 1:
                    raise ValueError("Repeated job ID")
            except (KeyError, ValueError, TypeError) as exc:
                ident = item.get("Id") if isinstance(item, dict) else None
                skipped.append(dict(position=pos, job_id=ident if isinstance(ident, str) else None,
                                    reason=str(exc)))
                continue
            # Optional preview fields must not hide an otherwise valid listing or detail.
            for key, field, parse in (("summary", "ShortDescriptionStr", summary),
                                      ("workplace", "WorkplaceType", optional_text)):
                try:
                    row[key] = parse(item[field] if args.keyword else item.get(field))
                except (KeyError, ValueError):
                    row[key] = None
                    field_issues.append(dict(position=pos, job_id=row["job_id"], field=key))
            rows.append(row)
        fields = ("title", "location", "summary", "workplace") if args.keyword else ("title", "location")
        matches = [r for r in rows if (not args.id or r["job_id"] == args.id)
                   and (not query or any(query in plain(r[field]) for field in fields))]
        meta.update(total=len(raw), returned=len(matches), paging_complete=True,
                    latest_data=max((r["posted"] for r in rows), default=None), notice=NOTE,
                    skipped_count=len(skipped), partial=bool(skipped or field_issues), skipped=skipped,
                    field_issues=field_issues)
        if not raw:
            meta["notice"] += " None listed. Current vacancies unknown."
            return result_envelope([], meta)
        if not matches:
            if skipped or (args.keyword and field_issues):
                return error_envelope(6, "No verified match in incomplete listings", meta)
            return error_envelope(2, "No matching public listings on this board", meta)
        if args.id:
            detail(matches[0], host, site, now)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        meta.update(returned=0, paging_complete=False)
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        meta.update(returned=0, paging_complete=False)
        return error_envelope(6, f"Cannot verify careers board: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        stream = sys.stderr if "error" in data else sys.stdout
        print(m["publisher"], m["source_url"], "retrieved", m["retrieved_at"], file=stream)
        if "error" in data:
            print(data["error"]["message"], file=stream)
        if "total" in m:
            print(m["returned"], "of", m["total"], "listings.", m["notice"], file=stream)
        if m.get("skipped"):
            print("Partial. Skipped", m["skipped_count"], m["skipped"], file=stream)
        if m.get("field_issues"):
            print("Partial. Unverified fields", m["field_issues"], file=stream)
        for row in data["results"]:
            print(row["job_id"], row["title"], row["location"], row["url"], sep=" | ")
            if row["summary"]:
                print(row["summary"])
            if row["workplace"] and "posted_at_nz" not in row:
                print("Workplace", row["workplace"])
            print("Posted", row["posted"], "listing end", row["posting_end_date"] or "unknown")
            if "posted_at_nz" in row:
                print("NZ posting times", row["posted_at_nz"], "to", row["posting_ends_at_nz"] or "unknown")
                print("Schedule", row["schedule"] or "unknown", "type", row["position_type"] or "unknown",
                      "workplace", row["workplace"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
