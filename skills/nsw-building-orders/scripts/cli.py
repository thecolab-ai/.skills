#!/usr/bin/env python3
"""Read Building Commission NSW residential orders by register text and type."""
import argparse
import unicodedata
from collections import Counter
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.nsw.gov.au"
BASE = "https://" + HOST
PATH = "/departments-and-agencies/building-commission/register-of-building-work-orders"
URL = BASE + PATH
API = BASE + "/api/v1/elasticsearch/prod_content/_search"
OWNER = "Building Commission NSW"
CREDIT = ("© State of New South Wales. For current information go to www.nsw.gov.au. "
          "CC BY 4.0 with exceptions. Selected fields and formatted dates.")
ZONE = "Australia/Sydney"
NOTE = ("Publication dates only. Register update date unknown. Search includes indexed notice text, excluding attachments. "
        "Check linked notices. No determination of current compliance or licence status.")
KINDS = {"building-rectification": "Building work rectification orders", "prohibition": "Prohibition orders",
         "stop-work": "Stop work orders", "rectification": "Rectification orders"}
LIMIT = 500


class Invalid(ValueError):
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


def searchable(term):
    # The register mixes SP93231 and SP 93231, and varies address punctuation.
    term = " ".join(term.replace(",", " ").split()).replace(" & ", " and ")
    term = re.sub(r"\b(sp|dp) (?=\d)", r"\1", term)
    return re.sub(r"(?<=\d) */ *(?=(?:sp|dp)\d)", " ", term)


def notice_text(source):
    blocks = source.get("html_content")
    if not isinstance(blocks, list) or not blocks:
        return None
    parts = []
    for block in blocks:
        if not isinstance(block, str):
            return None
        # Inline formatting can split a word (e.g. 1<sup>st</sup>).
        part = re.sub(r"</?(?:strong|sup|a)\b[^>]*>", "", block, flags=re.I)
        part = text(re.sub(r"</?(?:p|br|hr|li|ol|ul)\b[^>]*>", " ", part, flags=re.I))
        if not part:
            return None
        parts.append(part)
    return " ".join(parts)


def query(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page or "Register of building work orders" not in page:
        raise ValueError("Missing or incomplete register")
    settings, = re.findall(r'<script [^>]*data-drupal-selector="drupal-settings-json"[^>]*>(.*?)</script>', page, re.S)
    config, = json.loads(settings)["dcsResourceSearchAndFilterBlock"].values()
    filters = [{"term": {"type": "resource"}}]
    fields = {}
    for group in config["queryVocabularies"]:
        field = group["indexField"]
        labels = [v["value"] for v in group["items"]]
        fields[field] = sorted(labels)
        filters.append({"terms": {field: labels}})
    if len(filters) != 3 or fields != {"agency_name": [OWNER], "name_category": sorted(KINDS.values())}:
        raise ValueError("Register search scope changed")
    return {"query": {"bool": {"must": [], "filter": filters}},
            "sort": [{"_score": "desc"}, {"resource_date": "desc"}], "size": LIMIT, "from": 0}


def one(source, field):
    values = source.get(field)
    if isinstance(values, list) and len(values) == 1:
        return values[0]
    return None


def text(value):
    if isinstance(value, str) and value.strip() and not re.search(r"[<>\ufffd]", value):
        return " ".join(html.unescape(value).split()) or None
    return None


def publication(stamp, today):
    if type(stamp) is int and stamp % 86400 == 43200 and 0 < stamp < 10**10:
        day = datetime.fromtimestamp(stamp, timezone.utc).date()
        if day <= today:
            return day.isoformat()
    return None


def records(data, today):
    shards, hits = data["_shards"], data["hits"]
    total, items = hits["total"]["value"], hits["hits"]
    if ("error" in data or any(type(shards[k]) is not int for k in ("failed", "successful", "total"))
            or data["timed_out"] is not False or data.get("terminated_early")
            or shards["failed"] != 0 or not 0 < shards["successful"] == shards["total"]
            or hits["total"]["relation"] != "eq" or type(total) is not int or not 0 <= total <= LIMIT
            or not isinstance(items, list) or len(items) != total):
        raise ValueError("Incomplete order listing, timed out or over the single-page limit")
    if not total and (set(data) != {"took", "timed_out", "_shards", "hits"} or hits["max_score"] is not None
                      or type(data["took"]) is not int or data["took"] < 0
                      or type(shards["skipped"]) is not int or shards["skipped"] != 0):
        raise ValueError("Unverified empty order listing")
    sources = []
    for item in items:
        source = item.get("_source") if isinstance(item, dict) else None
        sources.append(source if isinstance(source, dict) else {})
    keys = [one(s, "nid") for s in sources]
    paths = [one(s, "url") for s in sources]
    ids = Counter(k for k in keys if type(k) is int)
    urls = Counter(path for path in paths if isinstance(path, str))
    rows, skipped = [], []
    for pos, (source, key, path) in enumerate(zip(sources, keys, paths), 1):
        title = text(one(source, "title"))
        tags = source.get("name_category")
        kinds = [v for v in KINDS.values() if isinstance(tags, list) and v in tags]
        if (type(key) is not int or key < 1 or ids[key] != 1 or not isinstance(path, str)
                or not re.fullmatch(PATH + r"/[a-zA-Z0-9_-]+", path) or urls[path] != 1
                or not title or len(kinds) != 1 or source.get("agency_name") != [OWNER]
                or one(source, "status") is not True or one(source, "type") != "resource"
                or one(source, "name_resource_type") != "Order"):
            skipped.append(f"row {pos}: {title or 'unidentified order'}")
            continue
        detail = dict(summary=text(one(source, "summary")), published=publication(one(source, "resource_date"), today),
                      notice_text=notice_text(source))
        rows.append(dict(id=key, title=title, category=kinds[0], url=BASE + path, **detail,
                         unknown_fields=[k for k, v in detail.items() if v is None]))
    if items and not rows:
        raise ValueError("No verifiable notices")
    return rows, skipped


def fetch_register():
    raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=1500000)
    if final.partition("#")[0].removesuffix("/") != URL:
        raise ValueError("Redirected away from the order register")
    return raw.decode("utf-8", "replace")


def fetch_orders(filters):
    raw, _, final = nzfetch.fetch_bytes(API, data=json.dumps(filters).encode(), allowed_hosts=[HOST],
                                        headers={"Content-Type": "application/json"}, timeout=20, max_bytes=8000000,
                                        accept="application/json,*/*", expect_json=True)
    # A redirected POST can become a GET without the register filters.
    if final != API:
        raise ValueError("Cannot verify order filters after a search redirect")
    return json.loads(raw.decode("utf-8"))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--type", choices=KINDS)
    parser.add_argument("--search", help="Text from a title, summary or indexed notice body")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=CREDIT)

    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Supply non-blank search text")
        normalized = searchable(term)

        def matches(value):
            # Keep literal fragments such as "/DP 839174" and "Unit 3 &".
            label = plain(value)
            return term in label or (normalized and normalized in searchable(label))

        data = fetch_orders(query(fetch_register()))
        status = data.get("status") if isinstance(data, dict) else None
        if status in (401, 403, 429):
            raise nzfetch.Blocked(f"Register search denied access ({status})")
        if type(status) is int and 500 <= status < 600:
            raise nzfetch.FetchError(f"Register search unavailable ({status})")
        rows, skipped = records(data, datetime.now(ZoneInfo(ZONE)).date())
        selected = []
        for row in rows:
            if args.type and KINDS[args.type] != row["category"]:
                continue
            if any(matches(row[key]) for key in ("title", "summary", "notice_text")):
                selected.append(row)
            elif not row["summary"] or not row["notice_text"]:
                missing = ", ".join(key for key in ("summary", "notice_text") if not row[key])
                skipped.append(f"Order {row['id']}: missing {missing}")
        info = meta()
        info.update(total=data["hits"]["total"]["value"], returned=len(selected), paging_complete=True,
                    data_url=API, skipped=skipped, skipped_count=len(skipped), note=NOTE, timezone=ZONE,
                    partial=bool(skipped or any(r["unknown_fields"] for r in selected)))
        if not rows:
            info["note"] += " No orders listed. Compliance is unknown."
        elif not selected:
            return error_envelope(6 if skipped else 2, "No verified match in partial register" if skipped
                                  else "No matching order in titles, summaries or indexed notice text", info)
        return result_envelope(selected, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify NSW orders: {exc}", meta())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "notices. One response.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["published"] or "date unknown", r["category"], r["title"], sep=" | ")
            print(r["summary"] or "summary unknown", r["url"])
            print("Indexed notice |", r["notice_text"] or "unknown")
        print(CREDIT)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
