#!/usr/bin/env python3
"""Read Northern Territory Government bus alerts as published."""
import argparse
from datetime import date, datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Northern Territory Government"
ACST = timezone(timedelta(hours=9, minutes=30), "ACST")
BASE = "https://nt.gov.au/driving/public-transport-cycling/"
URLS = {"public": BASE + "public-buses/alerts-and-route-changes",
        "school": BASE + "public-school-buses/alerts-and-route-changes"}
NOTE = ("Page modification date only. Dates in the notices govern. Current operations unknown. "
        "Check the source for changes. Northern Territory times are ACST (UTC+09:30).")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(block):
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", block)).split())
    return re.sub(r" +([.,])", r"\1", text)


def withdrawn(block):
    return ("\ufffd" in clean(block) or re.search(
        r'<(?:s|strike|del|script|style|table|img|iframe)\b|line-through|display\s*:\s*none\b|'
        r'visibility\s*:\s*(?:hidden|collapse)\b|\shidden\b|\saria-hidden\s*=\s*["\']?true\b',
        block, re.I))



def read_section(block, url, skipped):
    """Keep region headings and list items together and preserve source order."""
    title, = re.findall(r'<h2\b[^>]*>(.*?)</h2>', block, re.S)
    if not clean(title) or withdrawn(block.split("</h2>")[0]):
        raise ValueError("unreadable heading")
    body = block.split("</h2>", 1)[1]
    item = re.compile(r'<(h3|p|li)\b[^>]*>.*?</\1>|</?(?:ul|ol)\b[^>]*>', re.S)
    tokens = list(item.finditer(body))
    rest = item.sub("", body)
    if (clean(rest) or withdrawn(rest) or not tokens
            or sum(bool(m[1]) for m in tokens) != len(re.findall(r'<(?:h3|p|li)\b', body))
            or sum(bool(m[1]) for m in tokens) != len(re.findall(r'</(?:h3|p|li)>', body))):
        raise ValueError("unexpected notice layout")
    grouped = any(m[1] == "h3" for m in tokens) or len(re.findall(r'<(?:ol|ul)\b', body)) > 1
    entries, group, in_list = [], None, None
    pending = None
    for pos, match in enumerate(tokens, 1):
        tag, line = match[1], match[0]
        if pending and (tag == "h3" or line.startswith("</")):
            skipped.append(pending)
            pending = None
        if not tag:
            if line.startswith("</"):
                if not in_list or line != f"</{in_list}>":
                    raise ValueError("unmatched list boundary")
                # A following list must have its own heading.
                in_list, group = None, None
            else:
                if in_list or withdrawn(line):
                    raise ValueError("nested or withdrawn list")
                in_list = line[1:3]
            continue
        if (tag == "li") != bool(in_list):
            raise ValueError("unexpected list item")
        if tag == "li" and grouped and not group:
            skipped.append(f"{clean(title)} line {pos} missing region")
            continue
        text = clean(line)
        if tag == "h3":
            group = text if text and not withdrawn(line) else ""
            if group:
                pending = f"{clean(title)} / {group} missing entries"
            else:
                skipped.append(f"{clean(title)} heading {pos}")
            continue
        # A blank or withdrawn line already has its own skip below.
        pending = None
        if not text or withdrawn(line) or group == "":
            skipped.append(f"{clean(title)} / {group or 'general'} line {pos}")
            continue
        links = [urljoin(url, html.unescape(href)) for href in re.findall(r'href="([^"]+)"', line)]
        entries.append(dict(group=group, text=text, links=[s for s in links if s.startswith("https://nt.gov.au/")]))
    if pending:
        skipped.append(pending)
    if in_list:
        raise ValueError("unclosed list")
    if not entries:
        raise ValueError("no readable entries")
    return dict(title=clean(title), entries=entries)


def parse(page, kind, meta, today):
    if (f"<h1>{kind.title()} bus alerts and route changes</h1>" not in page or "</html>" not in page
            or re.search(r"""rel=['"]next|load more|pagination""", page, re.I)):
        raise ValueError("Missing or incomplete bus alerts page")
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    modified = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").date()
    if modified > today:
        raise ValueError("Unexpected future modification date")
    (intro, listing), = re.findall(
        r'<div id="intro_\d+">(.*?)</div>(.*?)<div id="contact_\d+">\s*<h2>Contact</h2>', page, re.S)
    intro_text = clean(intro)
    if ("are published below." not in intro_text or intro_text.split("are published below.", 1)[1].strip()
            not in ("", "For the latest news and updates, follow Department of Logistics and Infrastructure on Facebook.")):
        raise ValueError("Unexpected introduction or ungrouped notice")
    blocks = re.findall(r'<div id="[a-zA-Z_0-9-]+">.*?</div>', listing, re.S)
    if re.sub(r'<div id="[a-zA-Z_0-9-]+">.*?</div>', "", listing, flags=re.S).strip():
        raise ValueError("Unrecognised alerts layout")
    rows, skipped = [], []
    for pos, block in enumerate(blocks, 1):
        try:
            rows.append(read_section(block, URLS[kind], skipped))
        except ValueError as exc:
            headings = re.findall(r"<h2.*?>(.*?)</h2>", block, re.S)
            label = clean(headings[0]) if headings else "untitled"
            skipped.append(f"Section {pos} ({label}): {exc}")
    meta.update(latest_data=modified.isoformat(), page_age_days=(today - modified).days,
                timezone="Australia/Darwin", notice=NOTE, listing=kind, total=len(blocks), returned=len(rows),
                paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    if not blocks:
        return error_envelope(2, f"No notices listed on page modified {modified}. Service status unknown.", meta)
    if not rows:
        return error_envelope(6, "No readable bus notices", meta)
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("listing", choices=URLS, nargs="?", default="public")
    parser.add_argument("--json", action="store_true")
    url = URLS["public"]
    try:
        args = parser.parse_args(argv)
        url = URLS[args.listing]
        page = nzfetch.fetch_text(url, allowed_hosts=["nt.gov.au"], max_bytes=1_000_000, timeout=15)
        return parse(page, args.listing, provenance(url, OWNER), datetime.now(ACST).date())
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        message = str(exc)
        if code == 4 and not isinstance(exc, nzfetch.RateLimited):
            message += " The site can refuse cloud servers. Try a home connection."
        return error_envelope(code, message, provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify alerts page ({exc})", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], "retrieved", m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print("Page modified", m["latest_data"], f'({m["page_age_days"]} days ago)', NOTE)
        print(m["returned"], "of", m["total"], "sections")
        if m["partial"]:
            print("Partial. Skipped", *m["skipped"], sep=" | ")
        for row in data["results"]:
            print(row["title"])
            for entry in row["entries"]:
                print(" ", entry["group"] or "", entry["text"], *entry["links"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
