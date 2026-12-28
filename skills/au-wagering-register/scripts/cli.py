#!/usr/bin/env python3
"""Look up ACMA interactive gambling register entries without contacting providers."""
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.acma.gov.au/check-if-gambling-operator-legal"
OWNER = "Australian Communications and Media Authority"
LICENCE = "CC BY 4.0 with exceptions. Australian Communications and Media Authority © Commonwealth of Australia."
WARNING = ("ACMA register entries only. Retain all trading name qualifiers. Shared hosts can have multiple "
           "entries. Current licence status, site identity, legality and safety are unknown.")
HOST = r"(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}"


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


def name_matches(term, label):
    # ACMA mixes joined brands, bracketed qualifiers and dotted company suffixes.
    def words(text):
        return " ".join(re.sub(r"[.,()]", " ", text).split())

    value = plain(label)
    if term in value or term in re.sub(r"[.,()]", "", value):
        return True
    query, listed = words(term), words(value)
    return query in listed or (" " in query and query.replace(" ", "") in listed.replace(" ", ""))


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def register(page, now):
    relations = re.findall(r"""\brel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    if ("</html>" not in page or page.count("<table") != 1
            or "Register of licensed interactive gambling providers" not in clean(page)
            or re.search(r"[?&]page=\d|pager__item", page, re.I)
            or any("next" in html.unescape(rel.strip("'\"")).casefold().split() for rel in relations)):
        raise ValueError("Unexpected or paged register")
    stamp, = re.findall(r'"dateModified"\s*:\s*"([^"]+)"', page)
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?[+-](?:[01]\d|2[0-3]):[0-5]\d", stamp):
        raise ValueError("Invalid ACMA modification timestamp")
    modified = datetime.fromisoformat(stamp)
    label, = re.findall(r"Last updated: (\d{1,2} [A-Za-z]+ \d{4})", clean(page))
    if (modified.tzinfo is None or modified.date() != datetime.strptime(label, "%d %B %Y").date()
            or modified > now):
        raise ValueError("Missing, conflicting, or future ACMA dates")
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    blocks = re.findall(r"(<tr\b[^>]*>)(.*?)</tr>", table, re.S)
    if (not blocks or len(blocks) != table.count("<tr") or len(blocks) != table.count("</tr>")
            or re.search(r"\browspan\s*=", table, re.I)):
        raise ValueError("Incomplete register")
    rows, skipped = [], []
    for index, (opening, block) in enumerate(blocks):
        tag = "td" if index else "th"
        raw = re.findall(fr"<{tag}\b[^>]*>(.*?)</{tag}>", block, re.S)
        cells = [clean(c) for c in raw]
        label = next((c[:100] for c in cells[:2] if c), "unnamed")
        if (len(cells) != 4 or block.count("<" + tag) != 4 or not all(cells)
                or "\ufffd" in html.unescape(block)
                or re.search(r"""\bcolspan\s*=|<(?:del|strike|s)\b|<[^>]*\shidden(?=[\s=>])"""
                             r"""|aria-hidden\s*=\s*["']?true|display\s*:\s*none|visibility\s*:\s*hidden"""
                             r"|text-decoration[^;>]*line-through", opening + block, re.I)):
            if not index:
                raise ValueError("Incomplete register headings")
            skipped.append(f"Row {index} incomplete or hidden: {label}")
            continue
        if not index:
            if cells != ["Trading name", "Licence holder", "URL", "Licensing authority"]:
                raise ValueError("Changed register headings")
            continue
        name, holder, website, authority = cells
        host = None
        if website != "No current URL":
            try:
                parsed = urlsplit(website)
                if parsed.scheme not in ("https", "http") or not re.fullmatch(HOST, parsed.netloc):
                    raise ValueError("Unexpected provider URL")
            except ValueError:
                skipped.append(f"Row {index} invalid website: {label}")
                continue
            host = parsed.hostname
        links = re.findall(r'<a\b[^>]*\shref="([^"]+)"', raw[3])
        link = links[0] if len(links) == 1 and len(re.findall(r"<a\b", raw[3], re.I)) == 1 else ""
        authority_url = link if re.fullmatch(r"https://(?:[a-z0-9-]+\.)+gov\.au/[\w./-]*", link) else None
        rows.append(dict(trading_name=name, licence_holder=holder, website_text=website,
                         host=host, licensing_authority=authority, authority_url=authority_url))
    if not rows:
        raise ValueError("No readable providers")
    return stamp, rows, skipped


def run(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--trading-name", help="Part of the published trading name")
    group.add_argument("--holder", help="Part of the licence holder name")
    group.add_argument("--authority", help="Part of the published licensing authority name")
    group.add_argument("--host", help="Exact hostname including www if listed, without scheme or path")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.limit <= 25 or args.offset < 0:
            raise Invalid("Use --limit 1 to 25 and --offset 0 or greater")
        if args.host is not None:
            if not re.fullmatch(HOST, args.host):
                raise Invalid("Use only the exact website host, including www if listed")
            key, term = "host", args.host.lower()
        else:
            if args.authority is not None:
                key, term = "licensing_authority", plain(args.authority)
            elif args.trading_name is not None:
                key, term = "trading_name", plain(args.trading_name)
            else:
                key, term = "licence_holder", plain(args.holder)
            if not any(c.isalnum() for c in term):
                raise Invalid("Provide a nonblank name")
        now = now or datetime.now(timezone.utc)
        body, _, final = nzfetch.fetch_bytes(URL, expect_json=False,
                                            allowed_hosts={"www.acma.gov.au"}, timeout=18, max_bytes=1500000)
        if final not in (URL, URL + "/"):
            raise ValueError("Unexpected destination for the requested page")
        page = body.decode("utf-8", "replace")
        stamp, rows, skipped = register(page, now)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        if now - datetime.fromisoformat(stamp) > timedelta(days=93):
            meta["warning"] = "ACMA page over 93 days old. Current status unknown."
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
            meta["warning"] = meta.get("warning", "") + f" Partial register. Skipped {len(skipped)}: " + ", ".join(skipped)
        if key == "host":
            hits = [r for r in rows if r[key] == term]
        else:
            hits = [r for r in rows if name_matches(term, r[key])]
        selected = hits[args.offset:args.offset + args.limit]
        if not selected and skipped:
            raise ValueError("An unreadable provider may match. " + meta["warning"])
        if not selected:
            raise Invalid("No matching entry at this offset. Licence status unknown.")
        end = args.offset + len(selected)
        meta.update(register_rows=len(rows) + len(skipped), total=len(hits), returned=len(selected), offset=args.offset,
                    next_offset=end if end < len(hits) else None, paging_finished=end == len(hits),
                    warning=(meta.get("warning", "") + " " + WARNING).strip())
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) or exc.status == 405 else 5
        return error_envelope(code, f"ACMA request failed. {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify ACMA register. {exc}", meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        meta = data["meta"]
        print(LICENCE, URL)
        print("Updated", meta["latest_data"], "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total"], "matches | next offset", meta["next_offset"])
        print(meta["warning"])
        print("Trading name | Licence holder | URL | Licensing authority | Authority link")
        for r in data["results"]:
            print(r["trading_name"], r["licence_holder"], r["website_text"], r["licensing_authority"],
                  r["authority_url"] or "Link unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
