#!/usr/bin/env python3
"""Check the Smart Water alert badge and headline for one IAWAI service area."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

# rel can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>]|$)""", re.I)

HOST = "www.smartwater.org.nz"
BASE = "https://www.smartwater.org.nz/alert-levels"
OWNER = "Smart Water (IAWAI)"
AREAS = {"hamilton": ("hamilton-city", "Hamilton", "Hamilton City"),
         "waikato": ("waikato", "Waikato District", "Waikato District")}
BADGES = ["water-alert-0-save-wai", "waterAlert1", "waterAlert2", "waterAlertLevel3", "waterAlertLevel4"]
NOTE = ("IAWAI customers only. Published text only. Update date, current enforcement and "
        "individual permissions unknown. See the linked level for conditions and exceptions. "
        "Times are local to New Zealand (Pacific/Auckland).")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def area_key(value):
    name = plain(value)
    for key, (_, _, area) in AREAS.items():
        if name in (key, plain(area), plain("IAWAI " + area)):
            return key
    raise InputError("Supply Hamilton City or Waikato District for IAWAI")


def details(page):
    """Read the leading editorial block only, excluding FAQs and other panels."""
    body = page.split("alert-level-svg", 1)[1].split("</section>", 1)[1]
    section = body.split("</section>", 1)[0]
    start = re.search(r'<div class="[^"]*\bcms-content">\s*<div class="mb-5">', section)
    if not start:
        if re.search(r"<(?:p|li)\b", section):
            raise ValueError("Changed alert details")
        return []
    block, end, _ = section[start.end():].partition("</div>")
    pattern = r"<(h2|p|li)>(.*?)</\1>"
    parts = re.findall(pattern, block, re.S)
    if (not end or text(re.sub(pattern, "", block, flags=re.S))
            or len(parts) != len(re.findall(r"<(?:p|li|h2)\b", block))
            or re.search(r"<(?:script|style|div)\b", block)):
        raise ValueError("Unexpected alert details")
    sections = []
    for tag, content in parts:
        content = re.sub(r"<br\b[^>]*>", " ", content, flags=re.I)
        value = " ".join(html.unescape(re.sub(r"<[^>]*>", "", content)).split())
        if tag == "h2" and value:
            sections.append(dict(heading=value, lines=[]))
        elif value and sections:
            sections[-1]["lines"].append(value)
        elif value or tag == "h2":
            raise ValueError("Missing alert detail heading")
    if not sections or not all(group["lines"] for group in sections):
        raise ValueError("Incomplete alert details")
    return sections


def alert_text(value):
    # Preserve the range separator even when the pages use different dashes.
    return plain(re.sub(r"(?<=\d)\s*[-\u2010-\u2015\u2212]\s*(?=\d)", " to ", value))


def section_text(groups):
    return [(alert_text(group["heading"]), [alert_text(line) for line in group["lines"]]) for group in groups]


def badge(page, url, title):
    canonical, = re.findall(r'<meta property="og:url" content="([^"]+)"', page)
    heading, = re.findall(r"<title>(.*?)</title>", page, re.S)
    if (canonical.removesuffix("/") != url.removesuffix("/") or page.count("</html>") != 1
            or plain(text(heading)) != plain(title + " | Smart Water")
            or page.count("alert-level-svg") != 1 or NEXT_PAGE.search(page) or "\ufffd" in page):
        raise ValueError("Unexpected alert page")
    icon, = re.finditer(r'<div class="alert-level-svg [^"]+" style="background-image: '
                        r'url\(/assets/Page-Images/([\w-]+)\.svg\);"></div>', page)
    number = BADGES.index(icon[1])
    section, body = page[icon.end():].split("</section>", 1)
    if number == 0:
        if text(section) or "cms-content" not in body:
            raise ValueError("Unexpected Save wai banner")
        section = body.split("cms-content", 1)[1].split("</section>", 1)[0]
    headline = re.search(r"<h2><strong>(.*?)</strong></h2>", section, re.S)
    if not headline or not text(headline[1]) or (number and text(section) != text(headline[1])):
        raise ValueError("Missing or ambiguous headline")
    return number, text(headline[1])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("area", type=area_key, choices=AREAS,
                        help="hamilton for Hamilton City, waikato for Waikato District")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        slug, title, area = AREAS[args.area]
        url = f"{BASE}/{slug}"
        page = re.sub(r"<!--.*?-->", "", fetch(url), flags=re.S)
        h1, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
        providers = re.findall(rf'<a href="/alert-levels/{slug}/?"[^>]*>(.*?)</a>', page, re.S)
        if (plain(text(h1)) != plain(title + " - You're on")
                or not any(plain(text(link)) == plain("IAWAI - " + area) for link in providers)):
            raise ValueError("Missing area label")
        level, headline = badge(page, url, title)
        label = f"Alert level {level}" if level else "Save wai"
        reference = f"{BASE}/alert-level-{level}"
        level_page = re.sub(r"<!--.*?-->", "", fetch(reference), flags=re.S)
        number, summary = badge(level_page, reference, label)
        if number != level or alert_text(summary) != alert_text(headline):
            raise ValueError("Alert pages disagree")
        published = details(page)
        if section_text(published) != section_text(details(level_page)):
            raise ValueError("Conflicting alert details")
        row = dict(area=area, provider="IAWAI", displayed_level=label, headline=headline,
                   level_url=reference, published_sections=published)
        meta = provenance(url, OWNER, licence="Smart Water. All rights reserved.")
        meta.update(total=1, paging_complete=True, note=NOTE, timezone="Pacific/Auckland")
        return result_envelope([row], meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Missing, changed or conflicting Smart Water pages. Alert unknown.",
                              provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta, row = data["meta"], data["results"][0]
        print(f"Smart Water · IAWAI · {row['area']} · one area, complete")
        print(f"{row['displayed_level']} — {row['headline']}")
        print(meta["note"])
        for group in row["published_sections"]:
            print("Smart Water ·", group["heading"])
            for line in group["lines"]:
                print("  " + line)
        print(row["level_url"])
        print(f"{meta['source_url']} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
