#!/usr/bin/env python3
"""Read published Ministry of Business, Innovation and Employment (MBIE) visitor information."""
import argparse
from datetime import datetime
import html
import re
import json
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch  # noqa: E402

# HTML rel is a space-separated list, e.g. rel="nofollow next".
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'>]*\s)?)?next(?=[\s"'/>])""", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


URL = "https://www.travellerdeclaration.govt.nz/"
OWNER = "Ministry of Business, Innovation and Employment (MBIE)"
LICENCE = "Crown copyright MBIE. CC BY 4.0 with exceptions. Formatting adapted."
PAGES = {"air": "completing-your-declaration/", "sea": "travelling-by-sea/", "cruise": "cruise/"}
# Contiguous headings, including the boundary after the last result.
SECTIONS = {
    "air": ("submitting-your-declaration", "long-haul-journey-and-stopovers",
            "changing-your-declaration", "travellers-who-do-not-need-to-complete-a-declaration",
            "support-and-help", "new-zealand-traveller-declaration-completing-your-declaration-short-version"),
    "sea": ("who-needs-to-complete-a-declaration", "how-to-start-a-declaration",
            "submitting-your-declaration", "changing-your-declaration", "when-you-arrive"),
    "cruise": ("completing-your-declaration", "how-to-start-a-declaration",
               "information-you-need-to-provide"),
}
PANELS = {"Travelling with a stopover": (2, "leave the airport"),
          "Travelling without a stopover": (2, "first leg"),
          "Travelling on multinational passports": (2, "passport"),
          "Changes to your flight or voyage": (3, "cancelled")}
CHECKS = {"air": [(10, "earliest", "Group or family"), None, (6, "resubmit", "passport control"),
                  (2, "transit area", "emergency"), (3, "paper declaration", "on arrival")],
          "sea": [(9, "crew", "exemptions"), (4, "online form"), (4, "last foreign port", "berthed"),
                  (4, "resubmit", "cruise")],
          "cruise": [(5, "first port", "last international port", "earlier"),
                     (12, "offline mode", "internet to submit", "Changing your declaration", "resubmit")]}
SCOPE = ("Selected NZTD sections only. Current applicability unknown. Relative times use the source's "
         "travel events. Sea and cruise pages use different first-port wording. "
         "No personal assessment or declaration submission.")


def plain(markup):
    markup = re.sub(r"</?(?:br|p|div|li|h[1-6])\b[^>]*>", " ", markup, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", markup)).split())


def section(title, content, checks):
    pattern = r"<(p|li|h3)\b[^>]*>(.*?)</\1>"
    lines = [plain(x) for _, x in re.findall(pattern, content, re.S)]
    if (len(lines) != checks[0] or not all(lines) or not title
            or any(word not in " ".join(lines) for word in checks[1:])
            or plain(re.sub(pattern, "", content, flags=re.S))
            or re.search(r"<(?:script|style|iframe|img|table|accordion)\b", content, re.I)):
        raise ValueError(f"Changed NZTD text in {title}")
    return {"heading": title, "paragraphs": lines}


def panels(content, skipped):
    found = re.findall(r'<accordion\b[^>]*:items="([^"]+)"', content)
    if len(found) != 1 or plain(content):
        raise ValueError("Missing or changed stopover guidance")
    items = json.loads(html.unescape(found[0]))
    if not isinstance(items, list) or not items or len(items) > len(PANELS):
        raise ValueError("Unexpected NZTD answers")
    rows = []
    for title, checks in PANELS.items():
        matches = [item for item in items if isinstance(item, dict) and item.get("title") == title]
        if len(matches) != 1 or not isinstance(matches[0].get("content"), str):
            skipped.append(title)
            continue
        try:
            rows.append(section(title, matches[0]["content"], checks))
        except ValueError:
            skipped.append(title)
    return rows


def parse(page, topic, empty, skipped):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if page.count("</html>") != 1 or NEXT_LINK.search(page) or re.search(r'pagination|\ufffd', page, re.I):
        raise ValueError("Incomplete or paginated NZTD page")
    dates = re.findall(r'Last updated:\s*<time datetime="([^"]+)">\1</time>', page)
    updated = "unknown"
    if topic != "cruise" or "Last updated" in page:
        if len(dates) != 1:
            raise ValueError("Missing NZTD update date")
        day = re.sub(r"^(\d+)(st|nd|rd|th) ", r"\1 ", dates[0])
        stamp = datetime.strptime(day, "%d %B %Y").date()
        if stamp > datetime.now(NZ).date():
            raise ValueError("Future NZTD update date")
        updated = stamp.isoformat()
    headers = list(re.finditer(r'<h2 data-anchor-id="([^"]+)"[^>]*>(.*?)</h2>', page, re.S))
    keys = [m[1] for m in headers]
    expected = SECTIONS[topic]
    start = keys.index(expected[0])
    # Air support and cruise app guidance extend the original selection.
    # A missing end marker for the extension leaves earlier sections bounded.
    required = expected[:-1] if topic in ("air", "cruise") else expected
    if len(set(keys)) != len(keys) or tuple(keys[start:start+len(required)]) != required:
        raise ValueError("NZTD headings changed")
    rows = []
    for i, check in enumerate(CHECKS[topic], start):
        title = plain(headers[i][2])
        if i+1 >= len(keys) or keys[i+1] != expected[i-start+1]:
            skipped.append(title or keys[i])
            continue
        content = page[headers[i].end():headers[i+1].start()]
        if (title and 'class="content__body"' in content and not plain(content)
                and not re.search(r"<(?!/?div\b|!--)", content, re.I)):
            empty.append(title)
            continue
        try:
            if check is None:
                rows.extend(panels(content, skipped))
            else:
                rows.append(section(title, content, check))
        except ValueError:
            skipped.append(title or keys[i])
    if not rows and skipped:
        raise ValueError("No verifiable guidance. Skipped " + ", ".join(skipped))
    return rows, updated


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, timeout=20, allowed_hosts={"www.travellerdeclaration.govt.nz"})
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected away from the requested page")
    return raw.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=PAGES)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        url += PAGES[args.topic]
        page = fetch(url)
        empty, skipped = [], []
        rows, updated = parse(page, args.topic, empty, skipped)
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"NZTD format error: {exc}", None
    else:
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=updated)
        meta.update(topic=args.topic, total=len(rows), paging_complete=True, partial=True, scope=SCOPE)
        if not rows:
            meta["scope"] = "No guidance listed in these sections. Requirements unknown. " + SCOPE
        elif empty:
            meta["scope"] = "No guidance listed for " + ", ".join(empty) + ". " + SCOPE
        meta.update(skipped=skipped, skipped_count=len(skipped))
        if skipped:
            meta["scope"] = (f"Skipped {len(skipped)}: " + ", ".join(skipped)
                             + ". Guidance may lack exceptions. " + meta["scope"])
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{len(rows)} sections | {meta['scope']}")
            for row in rows:
                print("", row["heading"], *row["paragraphs"], sep="\n")
            print(f"\n{url} | {OWNER} | {LICENCE} | Updated {updated} | Retrieved {meta['retrieved_at']}")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER, licence=LICENCE), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
