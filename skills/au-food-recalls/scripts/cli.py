#!/usr/bin/env python3
"""Read Australian food recalls from FSANZ."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.foodstandards.gov.au"
PATH = "/food-recalls/recall-alert"
INDEX = "https://" + HOST + PATH
OWNER = "Food Standards Australia New Zealand"
LICENCE = "© Food Standards Australia New Zealand. CC BY 4.0 except third-party and excluded material."
SLUG = r"[a-zA-Z0-9_-]+"
SCOPE = ("Index text only. Business and reason may be missing. A missing match does not "
         "establish safety or rule out a recall. Check the linked notice for batches.")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, timeout=10, allowed_hosts=[HOST])
    if final != url:
        raise ValueError("Unexpected FSANZ redirect")
    return body.decode("utf-8")


def plain(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def required(pattern, fragment):
    match = re.search(pattern, fragment, re.S)
    if not match:
        raise ValueError("Missing or changed FSANZ field")
    return match.group(1)


def published(label):
    day = datetime.strptime(label, "%d %B %Y").date()
    if day > datetime.now(timezone.utc).date() + timedelta(days=1):
        raise ValueError("Unexpected future publication date")
    return day.isoformat()


def parse_page(page, offset):
    count = re.search(r"Showing (\d+)–(\d+) of (\d+)", page)
    if not count or "</html>" not in page:
        raise ValueError("Missing FSANZ result count or incomplete page")
    first, end, total = map(int, count.groups())
    cards = re.findall(r'<article class="recall-card[ "].*?</article>', page, re.S)
    if not cards or first != offset + 1 or end != offset + len(cards) or end > total:
        raise ValueError("Unexpected page range or truncated recall cards")
    rows = []
    for card in cards:
        title = required(r'<h3 class="recall-card__title">(.*?)</h3>', card)
        slug = required(r'href="' + PATH + '/(' + SLUG + ')"', title)
        reason = re.findall(r'class="recall-card__type-label">(.*?)</span>', card)
        business = re.findall(r'class="recall-card__business">(.*?)</p>', card)
        locations = re.findall(r'class="recall-card__location-pill">(.*?)</li>', card)
        if not plain(title) or (not reason and "recall-card--no-type" not in card):
            raise ValueError("Missing recall title or type")
        rows.append(dict(
            product=plain(title), slug=slug, url=INDEX + "/" + slug,
            published=published(plain(required(r'class="recall-card__date">(.*?)</span>', card))),
            updated_badge="recall-card__updated-badge" in card,
            reason=plain(reason[0]) if reason else None,
            business=plain(business[0]) if business else None,
            locations=list(map(plain, locations)) or None,
        ))
    return rows, total


def parse_notice(page, slug):
    article = required(r'<article about="' + PATH + "/" + re.escape(slug) +
                       r'" class="food-recall full clearfix">(.*?)</article>', page)
    title = plain(required(r'<h1 class="title">(.*?)</h1>', page))
    date = published(plain(required(r'Recall published <time [^>]+>(.*?)</time>', article)))
    updated = plain(required(r'class="field-label recall-updated-date">(.*?)</div>', article))
    sections = re.findall(r'<section\s+class="recall-(?:summary|information)">(.*?)</section>',
                          article, re.S)
    # Keep each table row intact before splitting surrounding prose into lines.
    lines = []
    breaks = r"</?(?:br|p|div|h[1-6]|li)\b[^>]*>"
    for part in re.split(r"(<tr\b[^>]*>.*?</tr>)", "\n".join(sections), flags=re.S | re.I):
        if re.match(r"<tr\b", part, re.I):
            cells = re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", part, re.S | re.I)
            values = [plain(re.sub(breaks, " ", cell)).replace("|", r"\|") for cell in cells]
            lines.append("| " + " | ".join(values) + " |")
        else:
            lines.extend(text for block in re.split(breaks, part) if (text := plain(block)))
    body = "\n".join(lines)
    if not title or not all(word in body.casefold() for word in ("problem", "hazard", "what to do")):
        raise ValueError("Incomplete recall notice. Check the original page.")
    return dict(product=title, published=date, update_label=updated or None,
                notice_text=body, url=INDEX + "/" + slug)


def search(args, meta):
    term = args.query.strip().casefold() if args.query is not None else ""
    if args.query is not None and not term:
        raise InputError("Provide non-blank search text")
    if not 1 <= args.pages <= 25:
        raise InputError("--pages must be between 1 and 25")
    rows = []
    total = None
    for page in range(args.pages):
        url = INDEX if page == 0 else f"{INDEX}?page={page}"
        batch, size = parse_page(fetch(url), len(rows))
        if total is not None and total != size:
            raise ValueError("FSANZ total changed while paging")
        total = size
        rows.extend(batch)
        if len(rows) == total:
            break
    if len(set(r["slug"] for r in rows)) != len(rows):
        raise ValueError("Duplicate recalls while paging")
    dates = [r["published"] for r in rows]
    if dates != sorted(dates, reverse=True):
        raise ValueError("Recall order changed")
    matches = [r for r in rows if any(term in (r[k] or "").casefold()
                                     for k in ("product", "reason", "business"))]
    meta.update(latest_data=dates[0], oldest_scanned=dates[-1], total=total,
                scanned=len(rows), pages_read=page+1, paging_complete=len(rows) == total,
                matches=len(matches), scope=SCOPE)
    if not matches:
        meta["warning"] = "No index matches in the scanned pages. Recall status unknown."
    if (datetime.now(timezone.utc).date() - datetime.fromisoformat(dates[0]).date()).days > 60:
        meta["freshness"] = "unknown: newest alert over 60 days old"
    return matches


def run(argv):
    url = INDEX
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    listing = commands.add_parser("search", help="Search recent alert cards")
    listing.add_argument("query", nargs="?", help="Product, business or reason substring")
    listing.add_argument("--pages", type=int, default=1, help="Newest pages to scan (1–25)")
    notice = commands.add_parser("notice", help="Read a notice using its search slug")
    notice.add_argument("slug")
    for command in (listing, notice):
        command.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        extra = {}
        if args.action == "notice":
            if not re.fullmatch(SLUG, args.slug):
                raise InputError("Use a slug from search")
            url += "/" + args.slug
            rows = [parse_notice(fetch(url), args.slug)]
            extra.update(latest_data=rows[0]["published"], total=1, paging_complete=True,
                         scope="Notice text only. Check the source for images, attachments and layout.")
        else:
            rows = search(args, extra)
        return result_envelope(rows, {**provenance(url, OWNER, licence=LICENCE), **extra})
    except (InputError, nzfetch.FetchError, ValueError) as exc:
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], meta["source_url"], file=sys.stderr)
    else:
        print(meta["licence"], meta["source_url"], "retrieved", meta["retrieved_at"])
        if "scanned" in meta:
            print(f"{meta['matches']} matches in {meta['scanned']} of {meta['total']} alerts "
                  f"({meta['oldest_scanned']} to {meta['latest_data']})")
        for key in ("scope", "warning", "freshness"):
            if key in meta:
                print(meta[key])
        for row in result["results"]:
            print(row["published"], row["product"], row.get("update_label") or
                  ("UPDATED" if row.get("updated_badge") else ""))
            if "notice_text" in row:
                print(row["notice_text"])
            else:
                print(row["business"] or "Unknown business", row["reason"] or "Unknown reason",
                      ", ".join(row["locations"] or ["Locations unknown"]), sep=" | ")
            print(row["url"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
