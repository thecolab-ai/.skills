#!/usr/bin/env python3
"""Read reported NZ auction sales from AgentProp."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "AgentProp"
SITE = "https://agentprop.co.nz"
BASE = SITE + "/sold"
LOT = r"/auctions/[a-z0-9-]+/[a-z0-9-]+"
NZD = r"\$[1-9]\d{0,2}(?:,\d{3})*"
NOTE = ("NZD. Pacific/Auckland calendar dates. AgentProp tracks selected agencies only. "
        "Matches may extend beyond the named location. Figures may change and are not valuations. "
        "A null sale price means AgentProp did not publish an amount.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def alternate_spelling(text):
    """Remove accents and typographic punctuation while preserving the query case."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).split())


def clean(value):
    text = " ".join(html.unescape(value).split())
    if not text or "\ufffd" in text:
        raise ValueError("Missing card text.")
    return text


def price(value):
    if not re.fullmatch(NZD, value):
        raise ValueError("Missing or unsupported sale price.")
    return int(value[1:].replace(",", ""))


def card(path, block):
    if not re.fullmatch(LOT, path):
        raise ValueError("Unknown auction link.")
    address, = re.findall(r'<b class="pc-addr">([^<>]+)</b>', block)
    suburb, = re.findall(r'<span class="pc-meta">([^<>]+)</span>', block)
    more, = re.findall(r'<span class="pc-more">([^<>]+)</span>', block)
    agency, = re.findall(r'<span class="pc-agency">([^<>]+)</span>', block)
    stamp, = re.findall(r"<b>Sold at auction</b><span>([^<>]+)</span>", block)
    (amount, hidden), = re.findall(
        r'<span class="pc-num pc-bid"><span class="pc-lbl">Sold for</span>'
        r'(?:<b>([^<>]+)</b>(?:<small>[^<>]*</small>)?|<span class="pc-none">(—)</span>)</span>', block)
    datetime.strptime(stamp + " 2000", "%a, %d %b %Y")  # Validate even 29 Feb. The card omits year.
    return dict(address=clean(address), location_details=clean(suburb) + " · " + clean(more),
                agency=clean(agency), auction_date_label=stamp, auction_date=None, sold_nzd=None if hidden else price(amount),
                url=SITE + path)


def search(page, query, number):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    echoes = re.findall(r'<input type="search" name="q" value="([^"]*)"', page)
    if ([html.unescape(e) for e in echoes] != [query]
            or 'aria-current="page">Sold<small>' not in page):
        raise ValueError("Location or sold filter not confirmed.")
    (total, current, pages), = re.findall(
        r"<h2>([0-9,]+) propert(?:y|ies)(?:<small>Page (\d+) of (\d+)</small>)?</h2>", page)
    total = int(total.replace(",", ""))
    offset = 24 * (number - 1)
    if offset >= total and (total or number > 1):
        raise ValueError("Requested sales page is missing or out of range.")
    if not total:
        if "<h2>0 properties</h2>" not in page or page.count("</main>") != 1:
            raise ValueError("Missing or incomplete zero sales panel.")
        _, panel = page.split("<h2>0 properties</h2>")
        panel, _ = panel.split("</main>")
        hidden = re.findall(r'<input type="hidden" name="(q|outcome)" value="([^"]*)"', panel)
        if (re.search(r"""rel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b|href=['"]/auctions/|[?&]page=|class=['"]pager\b""", page, re.I)
                or [(key, html.unescape(value)) for key, value in hidden] != [("q", query), ("outcome", "sold")]
                or re.search(r"unavailable|unable to load|maintenance", page.replace(html.escape(query), ""), re.I)
                or not re.fullmatch(
                    r'\s*<form class="sorter"[^>]*>.*?</form>\s*</div>\s*<div class="chips">.*?</div>\s*'
                    r'<p class="empty">Nothing matches this search\. Remove a filter above, or '
                    r'<a href="/sold">clear the search</a>\.</p>\s*', panel, re.S)):
            raise ValueError("Unexpected content after zero sales.")
    if (number > 1 or current) and (current != str(number) or pages != str((total + 23) // 24)):
        raise ValueError("Inconsistent page count.")
    active = re.findall(r'<span class="here" aria-current="page">(\d+)</span>', page)
    if (total > 24 or active) and active != [str(number)]:
        raise ValueError("Page number not confirmed.")
    cards = re.findall(r'<a class="lot pcard"([^>]*)>(.*?)</a>', page, re.S)
    if len(cards) != min(24, total - offset) or page.count('class="lot pcard"') != len(cards):
        raise ValueError("Missing sale cards.")
    last = offset + len(cards) == total
    links = re.findall(r'rel="next" href="([^"]+)"', page)
    if (len(links) != int(not last)
            or len(re.findall(r"""\srel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b""", page, re.I)) != len(links)):
        raise ValueError("Unexpected pagination.")
    if links:
        params = {"q": query} if query else {}
        params["page"] = number + 1
        verify_url(urljoin(BASE, html.unescape(links[0])), BASE + "?" + urlencode(params))
    stamp, = re.findall(r'<p class="f-meta">[^<]*Updated (\d{1,2} [A-Z][a-z]{2})</p>', page)
    datetime.strptime(stamp + " 2000", "%d %b %Y")
    verified, skipped, seen = {}, {}, {}
    for position, (attrs, block) in enumerate(cards, 1):
        links = re.findall(r'\shref="([^"]+)"', attrs)
        path = links[0] if len(links) == 1 else ""
        try:
            row = card(path, block)
        except ValueError:
            skipped[position] = path if re.fullmatch(LOT, path) else f"card {position}"
            continue
        first = seen.setdefault(path, position)
        if first == position:
            verified[position] = row
        else:
            skipped[position] = f"card {position} repeats {path}"
            if first in verified and verified[first] != row:
                del verified[first]
                skipped[first] = f"card {first} conflicts with card {position} at {path}"
    rows = list(verified.values())
    skipped = [skipped[i] for i in sorted(skipped)]
    if total and not rows:
        raise ValueError("No verifiable sale cards.")
    return rows, dict(total=total, page=number, paging_complete=last, complete=total == len(rows),
                      skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                      next_page=None if last else number + 1, site_update_label=stamp,
                      date_basis="Card dates and site update omit year. Use detail for the full sale date.")


def detail(page, url):
    if re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [url]:
        raise ValueError("Unexpected auction URL.")
    header, = re.findall(r'<header class="lot-head">(.*?)</header>', page, re.S)
    (label, agency), = re.findall(r'<span class="stamp done">Sold at auction</span>'
                                  r'<span>Auction ([^<>]+)</span><span>([^<>]+)</span>', header)
    address, = re.findall(r"<h1>([^<>]+)</h1>", header)
    more, = re.findall(r'<p class="sub">([^<>]+)</p>', header)
    sale, repeated = re.findall(r'<dt>Sold for</dt><dd><b>([^<>]+)</b>', page)
    if (sale, repeated) in {("No bid log", "—"), ("—", "—")}:
        amount = None
    elif sale == repeated:
        amount = price(sale)
    else:
        raise ValueError("Conflicting sale prices.")
    date = datetime.strptime(label, "%a, %d %b %Y").date()
    if date > nztime.now().date() or date.strftime("%a") != label[:3]:
        raise ValueError("Unverified auction date.")
    row = dict(address=clean(address), location_details=clean(more), agency=clean(agency),
               auction_date_label=label, auction_date=date.isoformat(), sold_nzd=amount, url=url)
    summaries = re.findall(r'<dt>Sold for</dt><dd><b>[^<>]+</b><small>'
                           rf'(\d+ bids? recorded(?: · opened at {NZD})?)</small>', page)
    if amount is not None and len(summaries) == 1:
        row["bid_summary"] = summaries[0]
    return [row], dict(total=1, paging_complete=True, complete=True, latest_data=date.isoformat(),
                       date_basis="Auction date on detail page")


def verify_url(final, url):
    requested, received = urlsplit(url), urlsplit(final)
    params = parse_qs(requested.query, keep_blank_values=True)
    # The site's own pager uses /?outcome=sold instead of /sold.
    if requested.path == "/sold" and received.path == "/":
        requested = requested._replace(path="/")
        params["outcome"] = ["sold"]
    if (received._replace(query="", fragment="") != requested._replace(query="", fragment="")
            or parse_qs(received.query, keep_blank_values=True) != params):
        raise ValueError("Unexpected auction page, location or sale filter.")


def fetch_page(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"agentprop.co.nz"}, timeout=12, max_bytes=1_000_000, expect_json=False)
    verify_url(final, url)
    page = raw.decode("utf-8", "replace")
    if page.count("</html>") != 1:
        raise ValueError("Incomplete HTML.")
    return page


def run(argv):
    url = BASE
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        sub = parser.add_subparsers(dest="command", required=True)
        find = sub.add_parser("search", allow_abbrev=False)
        find.add_argument("location", nargs="?")
        find.add_argument("--page", type=int, default=1)
        one = sub.add_parser("detail", allow_abbrev=False)
        one.add_argument("url")
        for cmd in (find, one):
            cmd.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        note = NOTE
        if args.command == "search":
            query = unicodedata.normalize("NFC", (args.location or "").strip())
            if args.page < 1 or (args.location is not None and
                                 (not any(c.isalpha() for c in query) or len(query) > 100)):
                raise Invalid("Use a suburb or city and a positive page number.")
            params = {"q": query} if query else {}
            if args.page > 1:
                params["page"] = args.page
            url += "?" + urlencode(params) if params else ""
            rows, info = search(fetch_page(url), query, args.page)
            # Only a verified first-page zero can trigger a spelling retry.
            if not rows:
                alternate = alternate_spelling(query)
                if alternate != query and any(c.isalpha() for c in alternate):
                    url = BASE + "?" + urlencode({"q": alternate})
                    rows, info = search(fetch_page(url), alternate, 1)
                    note += f" No listings for {query!r}. Retried as {alternate!r}."
                    if info["next_page"]:
                        note += f" Use {alternate!r} for further pages."
        else:
            if not re.fullmatch(re.escape(SITE) + LOT, args.url):
                raise Invalid("Use an AgentProp auction URL from search.")
            url = args.url
            rows, info = detail(fetch_page(url), url)
        meta = provenance(url, OWNER)
        meta.update(**info, returned=len(rows), note=note, terms_url=SITE + "/terms")
        if not rows:
            meta["note"] += " None listed. Other sales unknown."
        return result_envelope(rows, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify sold results: {exc}", provenance(url, OWNER))


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(meta["returned"], "of", meta["total"], "sales.", meta["date_basis"], meta["note"])
        if meta.get("partial"):
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in out["results"]:
            amount = "price not disclosed" if row["sold_nzd"] is None else f"NZD {row['sold_nzd']:,}"
            print("{address} | {location_details} | {agency} | {auction_date_label} | Sold".format(**row), amount)
            if "bid_summary" in row:
                print(row["bid_summary"])
            print(row["url"])
        if meta.get("next_page"):
            print("Continue with --page", meta["next_page"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
