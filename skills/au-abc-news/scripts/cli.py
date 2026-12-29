#!/usr/bin/env python3
"""Read the initial Just In page from ABC News Australia."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.abc.net.au"
BASE = "https://" + HOST
URL = BASE + "/news/justin"
OWNER = "Australian Broadcasting Corporation"
CREDIT = "© ABC. Personal, non-commercial use only."
NOTE = "Initial Just In page only. Older pages are outside the search. All times UTC."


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


def collections_in(components):
    for entry in components:
        props = entry["component"]["props"]
        if "collection" in props and props.get("dataLayerPrepared", {}).get("moduleUri") == (
                "app://module/channel-justin-latest-news"):
            yield props
        if isinstance(props.get("children"), list):
            yield from collections_in(props["children"])


def listing(page):
    if "</html>" not in page or not re.search(r"<title\b[^>]*>Just In - ABC News</title>", page):
        raise ValueError("Unrecognised or truncated Just In page")
    raw, = re.findall(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)
    data = json.loads(raw)
    channel = data["props"]["pageProps"]["channelpage"]
    components = channel["components"]
    block, = collections_in(components)
    items, paging = block["collection"], block["pagination"]
    size, total = paging["size"], paging["total"]
    if (type(paging["offset"]) is not int or paging["offset"] != 0 or type(size) is not int or type(total) is not int or
            not isinstance(items, list) or total < 0 or size <= 0 or len(items) != min(size, total)):
        raise ValueError("Incomplete initial listing")
    if not total and (any(obj.get(k) for obj in (data, data["props"], data["props"]["pageProps"], channel, block, paging)
                              for k in ("error", "errors", "next"))
                      or re.search(r"""<article\b|rel\s*=\s*['"]next|unable to load|service unavailable|maintenance""",
                                   page, re.I)):
        raise ValueError("Conflicting empty listing")
    return items, total


def label(text):
    if not isinstance(text, str) or not text.strip() or "\ufffd" in text:
        raise ValueError("Unreadable label")
    return " ".join(text.split())


def stamp(value):
    dt = datetime.fromisoformat(label(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Missing UTC offset")
    return dt.astimezone(timezone.utc)


def utc(dt):
    return dt.isoformat().replace("+00:00", "Z")


def story(item, counts, now):
    key, path = item["id"], item["link"]
    if not isinstance(key, str) or not re.fullmatch(r"[0-9]+", key) or counts[key] != 1:
        raise ValueError("Missing or repeated story ID")
    # Validate each decoded segment separately so an encoded slash cannot change the path.
    parts = path.split("/") if isinstance(path, str) else []
    if (len(parts) < 4 or parts[:2] != ["", "news"] or parts[-1] != key
            or any(not re.fullmatch(r"[\w-]+", unquote(part, errors="strict")) for part in parts[2:-1])):
        raise ValueError("Unverified link")
    tags = item.get("tags", [])
    if not isinstance(tags, list):
        raise ValueError("Changed topic format")
    first = stamp(item["dates"]["firstPublished"])
    last = stamp(item["dates"]["lastUpdated"])
    if not first <= last <= now:
        raise ValueError("Unconfirmed publication or update time")
    return dict(headline=label(item["title"]), topics=[label(t["title"]) for t in tags],
                first_published=utc(first), last_updated=utc(last), url=BASE + path)


def parse(page, query, now, meta):
    page = visible_html(page, keep_scripts=True)
    items, total = listing(page)
    if not total:
        meta.update(total=0, scanned=0, returned=0, paging_complete=True, partial=False,
                    skipped=[], skipped_count=0, note="No headlines listed. Coverage unknown. " + NOTE)
        return result_envelope([], meta)
    counts = Counter(i["id"] for i in items if isinstance(i, dict) and isinstance(i.get("id"), str))
    rows, skipped = [], []
    for pos, item in enumerate(items, 1):
        try:
            rows.append(story(item, counts, now))
        except (ValueError, KeyError, TypeError, OverflowError):
            skipped.append(f"Story {pos} (unverified headline, topic, dates or link, or duplicate ID)")
    if not rows:
        raise ValueError("No verifiable headlines")
    latest = max(stamp(r["first_published"]) for r in rows)
    note = NOTE
    if now - latest > timedelta(hours=24):
        note = "Newest verified publication is over 24 hours old. " + note
    selected = [r for r in rows if any(query in plain(s) for s in [r["headline"], *r["topics"]])]
    meta.update(latest_data=utc(latest), latest_data_kind="Newest verified first publication on page",
                total=total, scanned=len(items), returned=len(selected), paging_complete=total == len(items),
                partial=bool(skipped or total > len(items)), skipped=skipped, skipped_count=len(skipped), note=note)
    if not selected:
        message = "No verified match on initial page" + (" with unreadable stories" if skipped else "")
        return error_envelope(6 if skipped else 2, message, meta)
    return result_envelope(selected, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Phrase in a headline or topic label")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        phrase = parser.parse_args(argv).search
        query = "" if phrase is None else plain(phrase)
        if phrase is not None and not query:
            raise Invalid("Supply non-blank search text")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=2_000_000)
        if final.rstrip("/") != URL.rstrip("/"):
            raise ValueError("Redirected to a different page")
        page = raw.decode("utf-8", "replace")
        return parse(page, query, datetime.now(timezone.utc), provenance(URL, OWNER, licence=CREDIT))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        return error_envelope(6, f"ABC Just In unavailable ({exc})", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], URL, *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(CREDIT, m["note"])
        print(m["returned"], "matches,", m["scanned"], "scanned of", m["total"],
              "listed.", "Partial coverage." if m["partial"] else "")
        for issue in m["skipped"]:
            print(issue)
        for row in doc["results"]:
            print(row["headline"], ", ".join(row["topics"]) or "topic unknown", row["url"], sep=" | ")
            print("Published", row["first_published"], "updated", row["last_updated"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
