#!/usr/bin/env python3
"""Read Sydney Opera House What's On listings for a Sydney calendar date."""
import argparse
from datetime import datetime, date
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.sydneyoperahouse.com"
URL = ROOT + "/whats-on"
OWNER = "Sydney Opera House"
ZONE = "Australia/Sydney"
NOTE = ("Date-filtered listings only. Dates may describe the full run. Individual sessions, "
        "ticket availability, cancellations and update time are unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    value = " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())
    if not value:
        raise ValueError("Empty event field")
    return value


def card(block):
    (link, title), = re.findall(r'<a href="([^"]+)" class="card__link">(.*?)</a>', block, re.S)
    path = unescape(link)
    if not path.startswith("/") or path.startswith("//") or "\\" in path:
        raise ValueError("Unexpected show link")
    dates, = re.findall(r'<p class="card__dates">(.*?)</p>', block, re.S)
    venue, = re.findall(r'<p class="card__venue">(.*?)</p>', block, re.S)
    categories = re.findall(r'<p class="card__category">(.*?)</p>', block, re.S)
    if len(categories) > 1:
        raise ValueError("Ambiguous category")
    return dict(title=clean(title), venue=clean(venue), date_label=clean(dates), url=ROOT + path,
                category=clean(categories[0]) if categories else None)


def params(day, index):
    values = {"date_range[min]": day, "date_range[max]": day}
    if index:
        values["page"] = str(index)
    return values


def parse(page, day, index):
    if "</html>" not in page or "</main>" not in page or "\ufffd" in page:
        raise ValueError("Truncated or damaged calendar")
    page = re.sub(r"<!--.*?-->|<svg.*?</svg>", "", page, flags=re.S).split("</main>")[0]
    for key in ("min", "max"):
        values = re.findall(fr'name="date_range\[{key}\]" value="([^"]*)"', page)
        if values != [day]:
            raise ValueError("Selected date missing or changed")
    blocks = re.findall(r'<div class="card__content">(.*?)</div>', page, re.S)
    if not blocks and 'class="view-empty"' in page and index == 0:
        raise Invalid("No listings returned for that date. Coverage unknown.")
    if (not blocks or len(blocks) != page.count('class="views-view-responsive-grid__item"')
            or len(blocks) != page.count('class="card__link"') or 'class="view-empty"' in page):
        raise ValueError("Unexpected event grid")
    page = page.split('class="view-content"', 1)[-1]
    pages = re.findall(r'<a href="([^"]+)"[^>]*aria-current="page"', page)
    forward = re.findall(r'<a href="([^"]+)"[^>]*rel="next"', page)
    if 'class="pager__items' in page or index or forward:
        if len(pages) != 1 or len(forward) > 1 or bool(forward) != ("pager__item--next" in page):
            raise ValueError("Changed calendar pagination")
        for number, link in enumerate(pages + forward, index):
            expected = dict(params(day, number), page=str(number))
            if parse_qs(urlsplit(unescape(link)).query) != {k: [v] for k, v in expected.items()}:
                raise ValueError("Unexpected calendar page or date")
    return [card(block) for block in blocks], bool(forward)


def listings(day):
    rows = []
    urls = []
    for index in range(5):
        url = URL + "?" + urlencode(params(day, index))
        urls.append(url)
        page = nzfetch.fetch_text(url, allowed_hosts={"www.sydneyoperahouse.com"}, timeout=12, max_bytes=2000000)
        batch, more = parse(page, day, index)
        rows.extend(batch)
        if not more:
            break
    else:
        raise ValueError("Calendar exceeds five pages")
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Repeated show in calendar")
    meta = provenance(urls[0], OWNER, licence="Personal non-commercial use only")
    meta.update(date=day, timezone=ZONE, updated_at=None, notice=NOTE, total_matches=len(rows),
                returned=len(rows), paging_complete=True, page_urls=urls)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="YYYY-MM-DD, defaults to today in Sydney")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        today = datetime.now(ZoneInfo(ZONE)).date()
        if args.date is None:
            args.date = today.isoformat()
        try:
            if date.fromisoformat(args.date).isoformat() != args.date:
                raise ValueError()
        except ValueError:
            raise Invalid("Supply a Sydney date as YYYY-MM-DD") from None
        if args.date < today.isoformat():
            raise Invalid("Use today or a future Sydney date. This is not an archive.")
        url += "?" + urlencode(params(args.date, 0))
        data = listings(args.date)
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(url, OWNER))
    except ZoneInfoNotFoundError:
        data = error_envelope(3, "Australia/Sydney time zone data required", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"Source unavailable. {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        data = error_envelope(6, f"Invalid calendar. {exc}", provenance(url, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], url, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, url, "retrieved", meta["retrieved_at"])
        print(args.date, ZONE, meta["returned"], "listings.", NOTE)
        for row in data["results"]:
            print(row["title"], row["category"] or "category unknown", row["date_label"],
                  row["venue"], row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
