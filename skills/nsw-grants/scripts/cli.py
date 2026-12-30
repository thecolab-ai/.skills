#!/usr/bin/env python3
"""Find NSW Government grant application windows by topic."""
import html
import unicodedata
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "NSW Government"
HOST = "www.nsw.gov.au"
URL = "https://www.nsw.gov.au/grants-and-funding"
SEARCH = "https://www.nsw.gov.au/api/v1/elasticsearch/prod_content/_search"
LICENCE = "CC BY 4.0 with exceptions"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au."
SYDNEY = ZoneInfo("Australia/Sydney")
SIZE = 200
NOTICE = ("Finder application windows only. Sydney timestamps are index boundaries. Deadlines unconfirmed. "
          "Check the linked grant page for times, changes and eligibility. No index update date supplied.")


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


def verify(ok):
    if not ok:
        raise ValueError("Unexpected finder data")


def fetch_index(query):
    payload = json.dumps(query).encode()
    for url in (SEARCH, SEARCH + "/"):
        raw, _, final = nzfetch.fetch_bytes(
            url, data=payload, headers={"Content-Type": "application/json"},
            allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000,
            accept="application/json,*/*", expect_json=True)
        if final == url:
            return json.loads(raw.decode("utf-8"))
        # A redirect can turn the search into a GET. Replay the original
        # query once, only for the same endpoint with a trailing slash.
        if final != SEARCH + "/":
            raise ValueError("Unexpected NSW search redirect")


def fetch_windows(now):
    filters = [{"term": {"type": "grant"}}, {"term": {"status": "true"}},
               {"term": {"subtype": "grant"}},
               {"range": {"grant_date_range": {"gte": now, "format": "epoch_millis"}}}]
    query = {"_source": False, "size": SIZE, "query": {"bool": {"filter": filters}},
             "sort": [{"title.keyword": "asc"}, {"_id": "asc"}],
             "fields": ["title", "subtype", "status", "url", "field_summary", "grant_is_ongoing",
                        "grant_audience", "grant_amount", "grant_amount_text", "grant_amount_min",
                        "grant_amount_max", "grant_amount_single",
                        {"field": "grant_date_range", "format": "epoch_millis"}]}
    results = {}
    total = None
    while total is None or len(results) < total:
        query["from"] = len(results)
        data = fetch_index(query)
        shards = data["_shards"]
        verify("error" not in data and data["timed_out"] is False and data.get("terminated_early", False) is False
               and all(type(shards[k]) is int for k in ("failed", "successful", "total"))
               and type(shards.get("skipped", 0)) is int and 0 <= shards.get("skipped", 0) <= shards["total"]
               and not shards.get("failures") and shards["successful"] == shards["total"] > 0 and shards["failed"] == 0)
        hits = data["hits"]
        count = hits["total"]["value"]
        verify(hits["total"]["relation"] == "eq" and type(count) is int and 0 <= count <= 2000
               and (total is None or total == count))
        if count == 0:
            verify(set(data) <= {"took", "timed_out", "terminated_early", "_shards", "hits"}
                   and set(hits) == {"total", "max_score", "hits"} and hits["max_score"] is None)
        total = count
        verify(isinstance(hits["hits"], list) and len(hits["hits"]) == min(SIZE, total - len(results)))
        for hit in hits["hits"]:
            key = hit.get("_id") if isinstance(hit, dict) else None
            if not isinstance(key, str) or not key.strip():
                results[f"Unidentified hit {len(results) + 1}"] = None
                continue
            verify(key not in results)  # a repeated page is not a complete listing
            results[key] = hit.get("fields")
    return results


def clean_spacing(value):
    return " ".join(re.sub(r"[\u200b\u200c\u200d\ufeff]", "", value).split())


def search_key(value):
    return plain(value)


def text(s):
    verify(isinstance(s, str) and s.strip() and "\ufffd" not in s)
    cleaned = clean_spacing(s)
    verify(cleaned)
    return cleaned


def stamp(ms):
    verify(re.fullmatch(r"[0-9]{13}", ms))
    return datetime.fromtimestamp(int(ms) / 1000, SYDNEY).isoformat()


def funding(fields):
    # Custom wording can describe a shared pool or override placeholder bounds.
    if "grant_amount_text" in fields:
        words = fields["grant_amount_text"]
        if (isinstance(words, list) and len(words) == 1 and isinstance(words[0], str)
                and "\ufffd" not in words[0]):
            return clean_spacing(words[0]) or None
        return None

    def bound(key):
        values = fields.get(key)
        if isinstance(values, list) and len(values) == 1 and type(values[0]) is int and values[0] >= 0:
            return values[0]

    kind = fields.get("grant_amount")
    low, high = bound("grant_amount_min"), bound("grant_amount_max")
    if kind == ["single-figure"]:
        amount = bound("grant_amount_single")
        return f"${amount:,}" if amount else None
    if kind == ["range"] and low and high and low <= high:
        return f"From ${low:,} to ${high:,}"
    if high and (kind == ["up-to"] or (kind == ["range"] and low == 0)):
        return f"Up to ${high:,}"
    if kind == ["from"] and low:
        return f"From ${low:,}"
    return None


def windows(fields, now):
    verify(all(isinstance(fields.get(key), list) for key in
               ("status", "title", "url", "grant_is_ongoing", "grant_date_range")))
    status, = fields["status"]
    verify(fields["subtype"] == ["grant"] and status is True)
    title, = fields["title"]
    path, = fields["url"]
    verify(path.startswith("/grants-and-funding/") and path.removeprefix("/grants-and-funding/").strip("/")
           and not re.search(r"[\s?#\\]", path) and ".." not in unquote(path).split("/"))
    ongoing, = fields["grant_is_ongoing"]
    verify(type(ongoing) is bool)
    audience = fields.get("grant_audience", [])
    verify(isinstance(audience, list))
    summaries = fields.get("field_summary", [None])
    verify(isinstance(summaries, list))
    summary, = summaries
    details = dict(title=text(title), url="https://www.nsw.gov.au" + path,
                   summary=text(summary) if summary else None, audience=[text(a) for a in audience],
                   ongoing=ongoing, funding=funding(fields))
    rows = []
    for period in fields["grant_date_range"]:
        verify(set(period) in ({"gte", "lte"}, {"gte"}))
        start = stamp(period["gte"])
        end = stamp(period["lte"]) if "lte" in period else None
        verify(end or ongoing)
        if end:
            verify(int(period["gte"]) <= int(period["lte"]))
            if int(period["lte"]) < now:
                continue
        midnight = bool(end and "T00:00:00+" in end)
        rows.append(dict(details, finder_start=start, finder_end=end,
                         window="upcoming" if int(period["gte"]) > now else "current",
                         date_warning=("Midnight boundary. The grant page may list the preceding day. "
                                       "Closing date unknown until verified there.") if midnight else None))
    verify(rows)
    return rows


def lookup(argv, as_of=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="case-insensitive substring in title or summary")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = search_key(args.search or "")
        if args.search is not None and not any(c.isalnum() for c in term):
            raise Invalid("Enter a grant name or topic")
        as_of = as_of or datetime.now(SYDNEY)
        now = int(as_of.timestamp() * 1000)
        entries = fetch_windows(now)
        rows, skipped = [], []
        for key, fields in entries.items():
            try:
                rows.extend(windows(fields, now))
            except (TypeError, ValueError, AttributeError, KeyError, OverflowError, OSError):
                skipped.append(key)
        if entries and not rows:
            raise ValueError("No readable grant dates")
        selected = [r for r in rows if term in search_key(r["title"]) or term in search_key(r["summary"] or "")]
        selected.sort(key=lambda r: (r["finder_end"] or "9999", r["finder_start"], r["title"]))
        meta = provenance(URL, OWNER, licence=LICENCE)
        meta.update(as_of=as_of.isoformat(), timezone="Australia/Sydney", credit=CREDIT, notice=NOTICE,
                    total_grants=len(entries), total_windows=len(rows), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped_grant_ids=skipped, skipped_count=len(skipped))
        if not entries:
            meta["notice"] += " No grants listed. Other opportunities remain unknown."
        elif not selected and skipped:
            return error_envelope(6, "No verified match in partial grant results", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (TypeError, ValueError, KeyError, AttributeError):
        return error_envelope(6, "Cannot verify NSW grant dates, fields or complete search results", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, LICENCE, URL, "Retrieved", m["retrieved_at"])
        print(m["notice"])
        print("As of {as_of}, {returned} of {total_windows} readable windows across {total_grants} grants. "
              "All pages fetched.".format(**m))
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "grants. Matches unknown for", *m["skipped_grant_ids"])
        for row in data["results"]:
            print("\n" + row["title"], row["url"], sep="\n")
            print("Finder window", row["window"], row["finder_start"], "to", row["finder_end"] or "unknown",
                  "(listed as ongoing)" if row["ongoing"] else "")
            if row["date_warning"]:
                print(row["date_warning"])
            print("Audience", ", ".join(row["audience"]) or "unknown")
            print("Finder funding", row["funding"] or "unknown")
            print(row["summary"] or "Summary unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
