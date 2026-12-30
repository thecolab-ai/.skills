#!/usr/bin/env python3
"""Search ACMI Melbourne programme cards."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.acmi.net.au/whats-on/"
OWNER = "ACMI"
CREDIT = "ACMI text, CC BY unless otherwise noted"
NOTE = ("Featured programme only. Wording as displayed, Melbourne local time. No individual "
        "session or availability check. Absence of a Free badge leaves price unknown.")
CARD_LINK = re.compile(r'<a href="(/whats-on/[a-zA-Z0-9_/-]+)"')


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


def clean(text):
    return " ".join(unescape(re.sub("<[^>]+>", " ", text)).split())


def listing(card):
    if "</a>" not in card:
        raise ValueError("Missing card link")
    card, after = card.split("</a>", 1)
    # The second link may lead off site. Only read its printed label.
    after = re.sub(r"<script\b[^>]*>.*?</script>", "", after, flags=re.S | re.I)
    actions = [clean(label) for label in re.findall(
        r'<span class="button__label[^"]*">\s*<span>(.*?)</span>', after, re.S)]
    if not all(actions) or "\ufffd" in " ".join(actions) or clean(after) != " ".join(actions):
        raise ValueError("Unreadable programme action")
    path, = CARD_LINK.findall(card)
    title, = re.findall(r'<h3[^>]*>(.*?)</h3>', card, re.S)
    kind, = re.findall(r'<div class="[^"]*event-type-label">(.*?)</div>', card, re.S)
    tags = [clean(t) for t in re.findall(r'<span class="event-card__label [^"]*">(.*?)</span>', card, re.S)]
    schedule = [clean(t) for t in re.findall(r'<p[^>]*>(.*?)</p>', card, re.S)]
    title, kind = clean(title), clean(kind)
    visible = clean(card)
    if ("\ufffd" in visible or not title or not kind or not schedule or not all(tags + schedule)
            or visible != " ".join([*tags, kind, title, *schedule])):
        raise ValueError("Missing or unexpected programme text")
    return dict(title=title, kind=kind, tags=tags, schedule=schedule, action_labels=actions,
                url="https://www.acmi.net.au" + unescape(path))


def parse(page, now):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    relations = re.findall(r"""\brel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    if ('</html>' not in page or '<!--' in page or re.search(r'pagination|load more', page, re.I)
            or any("next" in unescape(rel.strip("'\"")).casefold().split() for rel in relations)):
        raise ValueError("Missing or paged programme")
    graph_json, *events = re.findall(r'<script[^>]*type="application/ld\+json">(.*?)</script>', page, re.S)
    graph = json.loads(graph_json)
    entry, = [e for e in graph["@graph"] if e["@type"] == "CollectionPage" and e["url"] == URL]
    modified = entry["dateModified"]
    if not isinstance(modified, str):
        raise ValueError("Missing programme modification date")
    stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    if not stamp.tzinfo or stamp > now:
        raise ValueError("Page update time unavailable or future")
    cards = re.findall(r'<article\b[^>]*>(.*?)</article>', page, re.S)
    if (not cards or len(cards) != len(events) or len(cards) != page.count("<article")
            or len(cards) != page.count("</article>")):
        raise ValueError("Incomplete programme")
    # A broken schedule or event record does not make its link unique.
    counts = Counter(path for card in cards for path in CARD_LINK.findall(card.split("</a>", 1)[0]))
    rows, skipped = [], []
    for pos, (card, event) in enumerate(zip(cards, events), 1):
        try:
            url = json.loads(event)["url"]
            row = listing(card)
            if row["url"] != url:
                raise ValueError("Mismatched event link")
        except (ValueError, KeyError, TypeError):
            heading = re.search(r'<h3[^>]*>(.*?)</h3>', card, re.S)
            name = clean(heading[1]) if heading else ""
            link = CARD_LINK.search(card)
            skipped.append(f"Card {pos} {name or (link[1] if link else '')}".strip())
            continue
        if counts[row["url"].removeprefix("https://www.acmi.net.au")] > 1:
            skipped.append(f"Card {pos} {row['title']} (duplicate link)")
        else:
            rows.append(row)
    return modified, rows, now - stamp > timedelta(days=60), skipped


def lookup(args):
    if any(v is not None and not plain(v) for v in (args.title, args.kind)):
        raise Invalid("Supply a nonblank title or event type")
    body, _, final = nzfetch.fetch_bytes(URL, expect_json=False,
                                        allowed_hosts={"www.acmi.net.au"}, timeout=20, max_bytes=2500000)
    if final.removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Unexpected destination for the requested page")
    page = body.decode("utf-8", "replace")
    modified, rows, stale, skipped = parse(page, datetime.now(timezone.utc))
    term = plain(args.title) if args.title else ""
    kind = plain(args.kind) if args.kind else ""
    matches = [r for r in rows if term in plain(r["title"])
               and (not kind or kind == plain(r["kind"])) and (not args.free or "Free" in r["tags"])]
    meta = provenance(URL, OWNER, licence=CREDIT, latest_data=modified)
    meta.update(listed=len(rows) + len(skipped), skipped=skipped, skipped_count=len(skipped),
                returned=len(matches), total_matches=len(matches),
                paging_complete=True, partial_coverage=True, notice=NOTE + (" Stale programme, updated over 60 days ago." if stale else ""),
                timezone="Australia/Melbourne")
    if skipped:
        meta["notice"] += f" Skipped {len(skipped)} unreadable cards: " + ", ".join(skipped)
        if not matches:
            return error_envelope(6, "Cannot verify a match on the incomplete programme. " + meta["notice"], meta)
    if not matches:
        raise Invalid("No matching cards. Current event types include " + ", ".join(sorted({r["kind"] for r in rows})))
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--title", help="title substring")
    parser.add_argument("--kind", help="exact event type, e.g. Film Season")
    parser.add_argument("--free", action="store_true", help="require the Free badge")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"Source unavailable. {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError) as exc:
        data = error_envelope(6, f"Unusable ACMI programme. {exc}", provenance(URL, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"], CREDIT)
        print(f"{meta['returned']} of {meta['listed']} cards. Page updated {meta['latest_data']}.", meta["notice"])
        for row in data["results"]:
            print(*row["tags"], row["kind"], row["title"], *row["schedule"], *row["action_labels"], row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
