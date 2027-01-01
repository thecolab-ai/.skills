#!/usr/bin/env python3
"""Find New Zealand Customs OIA documents by title, summary or filename."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.customs.govt.nz"
BASE = "https://" + HOST
INDEX = BASE + "/information-releases-and-legislation/information-releases/official-information-act-requests"
OWNER = "New Zealand Customs Service"
ARCHIVES = {"general": "General", "media": "Media", "trade-data": "Trade Data", "jbms": "JBMS"}
SIZE = 500
NOTE = ("Selected published documents only. Publication dates are as displayed, without a time zone. "
        "Update schedule and current completeness unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition):
    if not condition:
        raise ValueError("Unexpected Customs archive")


def listing_url(page, archive):
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.I | re.S)
    headings = re.findall(r"<h1\b[^>]*>\s*([^<]+?)\s*</h1>", page)
    require(headings == [ARCHIVES[archive] + " OIAs"])
    groups = re.findall(r'<div id="listing-page"\s+data-api="/api/listing/items"\s+'
                        r'data-category="([a-f0-9]{32}(?:,[a-f0-9]{32})*)"[^>]*>', page)
    require(len(groups) == 1 and len(set(groups[0].split(","))) == (2 if archive == "general" else 1))
    return BASE + "/api/listing/items?" + urlencode(dict(
        category=groups[0], pageNumber=1, pageSize=SIZE, sortAscending="true", sortBy="Recent"))


def document(row, today):
    day = datetime.strptime(row["publishDate"], "%d %b %Y").date()
    require(day <= today)
    path, extension = row["url"], row["docType"]
    require(extension in ("pdf", "xlsx") and re.fullmatch(r"/media/[\w-]+/[\w.-]+\." + extension, path))
    title, summary, size = (row[k].strip() for k in ("title", "description", "docSizeDisplay"))
    require(title and size and "\ufffd" not in title + summary + size)
    return dict(published=day.isoformat(), title=title, summary=summary or None,
                file_type=extension.upper(), size=size, url=BASE + path, filename=path.rsplit("/", 1)[1])


def skipped_name(row):
    if isinstance(row, dict):
        title, path = row.get("title"), row.get("url")
        if isinstance(title, str) and title.strip():
            return title.strip()
        if isinstance(path, str) and re.fullmatch(r"/media/[\w-]+/[\w.-]+", path):
            return path.rsplit("/", 1)[1]
    return None


def parse(payload):
    data = json.loads(payload)
    rows = data["results"]
    require(type(data["pageNumber"]) is int and data["pageNumber"] == 1
            and type(data["pageSize"]) is int and data["pageSize"] == SIZE and isinstance(rows, list)
            and type(data["totalResults"]) is int and len(rows) == data["totalResults"] <= SIZE
            and not data.get("error") and not data.get("errors") and not data.get("nextPage"))
    if not rows:
        require(data == dict(totalResults=0, pageNumber=1, pageSize=SIZE, categoriesDisplay=None, results=[]))
        return [], []
    records, seen, skipped = [], set(), []
    today = datetime.now(NZ).date()
    for pos, row in enumerate(rows, 1):
        try:
            record = document(row, today)
            require(record["url"] not in seen)
        except (ValueError, KeyError, TypeError, AttributeError):
            skipped.append(dict(position=pos, name=skipped_name(row)))
            continue
        require(not records or record["published"] <= records[-1]["published"])
        seen.add(record["url"])
        records.append(record)
    require(records)
    return records, skipped


def fetch(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.netloc != HOST
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(received.query, keep_blank_values=True, errors="strict")
            != parse_qs(requested.query, keep_blank_values=True, errors="strict")):
        raise ValueError("Redirect changed the requested page or search")
    return data.decode("utf-8-sig")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("archive", choices=ARCHIVES)
    parser.add_argument("--topic", help="Substring of the title, summary or filename, ignoring case")
    parser.add_argument("--no-filename", action="store_true", help="Search only the title and summary")
    parser.add_argument("--limit", default=10, type=int, help="Newest matches to return (1–500)")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.limit <= SIZE or (args.topic is not None and not plain(args.topic)):
            raise InputError("Use a nonblank topic and a limit between 1 and 500.")
        url += "/" + args.archive + "-oias"
        api = listing_url(fetch(url), args.archive)
        records, skipped = parse(fetch(api))
        meta = provenance(url, OWNER, licence="CC BY 4.0 unless otherwise stated", latest_data=records[0]["published"] if records else None)
        topic = plain(args.topic)
        fields = ("title", "summary") if args.no_filename else ("title", "summary", "filename")
        matches = [r for r in records if any(topic in plain(r[k]) for k in fields)]
        meta.update(api_url=api, archive=args.archive, note=NOTE, total=len(records) + len(skipped), paging_complete=True,
                    search_fields=fields,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    matched=len(matches), returned=min(args.limit, len(matches)), truncated=len(matches) > args.limit)
        if skipped:
            meta["note"] += " Latest date and matches cover verified documents only."
            if not matches:
                return error_envelope(6, f"No verified match in incomplete index. Skipped {len(skipped)} {skipped}", meta)
        if not records:
            meta["note"] += " No documents listed. Disclosure coverage unknown."
        elif not matches:
            scope = "title or summary" if args.no_filename else "title, summary or filename"
            return error_envelope(2, f"No matching {scope} in this Customs archive.", meta)
        return result_envelope(matches[:args.limit], meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if isinstance(exc, (nzfetch.RateLimited, nzfetch.Blocked)):
            return error_envelope(4, "Customs blocked or rate limited this request. Stop and wait.",
                                  provenance(url, OWNER), retry_after=exc.retry_after)
        return error_envelope(5, "Network error fetching Customs listings.", provenance(url, OWNER))
    except (ValueError, KeyError, TypeError, AttributeError):
        return error_envelope(6, "Customs index incomplete or changed. Check the listing page.",
                              provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        m = out["meta"]
        print(f"{OWNER} · {m['archive']} · {m['returned']} of {m['matched']} matches in {m['total']} documents")
        print(f"Latest publication {m.get('latest_data') or 'unknown'}. {m['note']}")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in out["results"]:
            print(row["published"], row["title"], row["file_type"], row["size"], row["url"], sep=" | ")
            if row["summary"]:
                print(" ", row["summary"])
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
