#!/usr/bin/env python3
"""Read Health New Zealand job advertisements from the public careers feed."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "jobs.tewhatuora.govt.nz"
ROOT = "https://" + HOST
FEED = ROOT + "/jobtools/jn_search_xml.pr_get_jobad_search_filters?in_organid=19739"
OWNER = "Health New Zealand | Te Whatu Ora"
NOTICE = ("Feed listings only. Feed freshness, availability and exact closing time unknown. Dates assumed NZ local. "
          "Multi-location fields may be incomplete. Distant closing dates may be placeholders.")
PAGE_SIZE = 25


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


def field(text):
    value = " ".join(html.unescape(text).split()) if isinstance(text, str) else ""
    if not value or "<" in text or re.fullmatch(r"<[^>]*>", value) or "�" in value:
        raise ValueError("Invalid job field")
    return value


def reference_matches(rows, query):
    exact = [row for row in rows if row["reference"].casefold() == query.strip().casefold()]
    if exact:
        return exact
    # Keep boundary dashes significant when plain() collapses whitespace.
    def key(value):
        return plain("[" + value.strip() + "]")

    wanted = key(query)
    return [row for row in rows if key(row["reference"]) == wanted]


def link(href):
    if re.fullmatch(r"/jobs/(?:19739/)?[A-Za-z0-9_-][A-Za-z0-9_.-]*", href):
        return ROOT + href
    match = re.match(r"(jncustomsearch\.viewFullSingle\?in_organid=19739&in_jnCounter=\d+)(?:&|$)",
                     html.unescape(href))
    if not match:
        raise ValueError("Unrecognised job link")
    return ROOT + "/jobtools/" + match[1]


def listings(data, today):
    group, = data["RASP"]["JOBS"]
    total, = group["total"]
    jobs = group["jobs"]
    if not isinstance(jobs, list) or total["count"] != str(len(jobs)):
        raise ValueError("Missing or incomplete job feed")
    if not jobs and data != {"RASP": {"JOBS": [{"total": [{"count": "0"}], "jobs": []}]}}:
        raise ValueError("Unrecognised empty job feed")
    by_url, skipped, conflicts = {}, [], set()
    for position, job in enumerate(jobs, 1):
        try:
            row = advertisement(job, today)
            url = row["url"]
            if url in by_url:
                if by_url[url][1] != row:
                    conflicts.add(url)
                raise ValueError("Duplicate job link")
            by_url[url] = position, row
        except (ValueError, KeyError, TypeError, AttributeError):
            fields = job if isinstance(job, dict) else {}
            skipped.append(dict(position=position, reference=label(fields.get("jobreference")),
                                title=label(fields.get("positionTitle"))))
    rows = []
    for url, (position, row) in by_url.items():
        if url in conflicts:
            skipped.append(dict(position=position, reference=row["reference"], title=row["title"]))
        else:
            rows.append(row)
    return rows, sorted(skipped, key=lambda item: item["position"])


def label(value):
    try:
        return field(value)
    except ValueError:
        return None


def advertisement(job, today):
    # The feed sometimes supplies multi-value markers or codes instead of expertise labels.
    expertise = [v for k in ("exp1", "exp2", "exp3") if (v := label(job.get(k))) and not v.isdigit()]
    url = link(job["href"])
    posted = datetime.strptime(job["dateposted"], "%d-%b-%Y").date()
    closes = datetime.strptime(job["closedate"], "%d-%b-%Y").date()
    if posted > today or closes < posted:
        raise ValueError("Inconsistent dates")
    return dict(expertise=expertise, title=field(job["positionTitle"]), reference=field(job["jobreference"]),
                job_type=field(job["jobtype"]), agency=field(job["agency"]),
                location=field(job["location"]), island=field(job["island"]),
                region=None if job["region"] == "<MULTIH08B>" else field(job["region"]),
                district=None if job["district"] == "<MULTIH08C>" else field(job["district"]),
                posted=posted.isoformat(), closes=closes.isoformat(), closing_date_past=closes < today,
                url=url)


def fetch_json(url, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **kwargs)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested URL or filters")
    return json.loads(body)


def run(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--title", help="title substring")
    parser.add_argument("--job-type", help="job type substring, e.g. part-time or casual")
    parser.add_argument("--location", help="substring of location, island, region or district")
    parser.add_argument("--reference", help="exact reference (may match several ads)")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if any(v is not None and not plain(v) for v in (args.reference, args.title, args.location, args.job_type)):
            raise Invalid("Supply non-blank filters")
        if args.page < 1:
            raise Invalid("Page numbers start at 1")
        data = fetch_json(FEED, allowed_hosts=[HOST], timeout=20, max_bytes=6000000)
        rows, skipped = listings(data, today or datetime.now(NZ).date())
        meta = provenance(FEED, OWNER, latest_data=max((r["posted"] for r in rows), default=None))
        meta.update(feed_total=len(rows) + len(skipped), partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        if args.reference:
            rows = reference_matches(rows, args.reference)
        title, location, job_type = map(plain, (args.title, args.location, args.job_type))
        matches = [r for r in rows if title in plain(r["title"])
                   and (not job_type or job_type in plain(r["job_type"]))
                   and any(location in plain(r[k]) for k in ("location", "island", "region", "district"))]
        if not matches and meta["feed_total"]:
            if skipped:
                return error_envelope(6, "Cannot verify matches in an incomplete careers feed", meta)
            raise Invalid("Check the filters against the advertised titles, places, job types and references.")
        matches.sort(key=lambda r: (r["posted"], r["url"]), reverse=True)
        start = (args.page - 1) * PAGE_SIZE
        selected = matches[start:start + PAGE_SIZE]
        if not selected and args.page > 1:
            if skipped:
                return error_envelope(6, "Cannot verify page in an incomplete careers feed", meta)
            raise Invalid("Page outside matching advertisements")
        pages = (len(matches) + PAGE_SIZE - 1) // PAGE_SIZE or 1
        meta.update(total=len(matches), returned=len(selected), page=args.page, pages=pages,
                    next_page=args.page + 1 if args.page < pages else None, paging_complete=pages == 1 and not skipped,
                    timezone="Pacific/Auckland", notice=NOTICE)
        if not meta["feed_total"]:
            meta["notice"] = "No jobs listed. Current vacancies unknown. " + NOTICE
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(FEED, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(FEED, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify careers feed ({exc})", provenance(FEED, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
        return data.get("error", {}).get("code", 0)
    if meta.get("partial"):
        stream = sys.stderr if "error" in data else sys.stdout
        print("Partial feed, skipped", meta["skipped_count"], "ads. Counts cover verified matches.", file=stream)
        for ad in meta["skipped"]:
            print(ad["position"], ad["reference"] or "unknown reference", ad["title"] or "", file=stream)
    if "error" in data:
        print(data["error"]["message"], FEED, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "|", meta["returned"], "of", meta["total"], "matches | page", meta["page"], "of", meta["pages"])
        print(meta["notice"])
        for r in data["results"]:
            place = " / ".join(dict.fromkeys(r[k] for k in ("island", "region", "district", "location") if r[k]))
            print(r["reference"], r["title"], r["agency"], place, r["job_type"], "posted " + r["posted"],
                  "closes " + r["closes"] + (" (past)" if r["closing_date_past"] else ""), r["url"], sep=" | ")
            if r["expertise"]:
                print("  Expertise", " / ".join(r["expertise"]))
        print(FEED, "latest verified post", meta.get("latest_data", "unknown"), "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
