#!/usr/bin/env python3
"""Read regular Food Supports listings from Sydney's Inner West Council."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

URL = "https://www.innerwest.nsw.gov.au/community-support/support-and-food-services"
NOTICE = ("Regular Food Supports only. Christmas meals and financial support excluded. "
          "Holiday hours, closures, availability and omitted details unknown. "
          "Text matches can include areas served or transport stops.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def require(condition):
    if not condition:
        raise ValueError("Incomplete directory")


def text(raw):
    raw = re.sub(r"<[^>]*>", " ", raw)
    return " ".join(html.unescape(raw).split())


def parse(page, today):
    require(page.count("</html>") == 1 and "\ufffd" not in page)
    require(not re.search(r"load more|[?&]page=\d", page, re.I))
    empty_page.no_next_page(page)
    stamp, = re.findall(r"Page last updated:\s*<strong>([^<]+)</strong>", page)
    updated = datetime.strptime(stamp, "%d %b %Y").date()
    require(updated <= today)
    heading = r'<h2 class="accordion__title"[^>]*>\s*'
    section, = re.findall(heading + r"Food Supports\s*</h2>(.*?)" + heading + r"Financial Supports\s*</h2>",
                          page, re.S)
    require("<h2" not in section and not re.search(r"<(?:script|style|table|iframe)\b", section))
    intro, *panels = section.split('<div class="ac accordion-item">')
    require(panels and not text(intro) and len(panels) == section.count('class="ac-trigger"'))
    rows = []
    for panel in panels:
        heading, body = panel.split('<div class="accordion-item__body wysiwyg-content">')
        name, = re.findall(r'<button type="button" class="ac-trigger">(.*?)</button>', heading, re.S)
        name = text(name)
        require(name and text(heading) == name and re.search(r"</div>\s*</div>\s*</div>", body))
        # One panel may contain several separate meal times or delivery areas.
        blocks = [text(value) for _, value in re.findall(r"<(p|h4|li)\b[^>]*>(.*?)</\1>", body, re.S)]
        blocks = [value for value in blocks if value]
        require(blocks and text(body) == " ".join(blocks))
        links = re.findall(r'<a href="(https://[^"]+)"', body)
        rows.append(dict(service=name, details=blocks, service_url=html.unescape(links[0]) if links else None))
    require(len({r["service"].casefold() for r in rows}) == len(rows))
    return rows, updated.isoformat(), (today - updated).days > 183


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["services"])
    parser.add_argument("query", nargs="?", help="part of a service name or description")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "Inner West Council", licence="© Inner West Council. No explicit reuse licence found.")

    try:
        args = parser.parse_args(argv)
        query = plain(args.query)
        if args.query is not None and not query:
            raise InputError("Supply a search term or omit it")
        today = today or datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.innerwest.nsw.gov.au"}, timeout=12, max_bytes=750000, same_page=True)
        rows, date, old = parse(page, today)
        results = [r for r in rows if any(query in plain(value) for value in [r["service"], *r["details"]])]
        if not results:
            raise InputError("No matching text in the council's regular Food Supports section")
        return result_envelope(results, dict(meta(), total=len(results), listed=len(rows), paging_complete=True,
                                             latest_data=date, timezone="Australia/Sydney", currency="AUD",
                                             note=NOTICE + (" Page updated over 183 days ago." if old else "")))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney timezone data required", meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Council listing changed or incomplete. Service details unknown.", meta())


def main(argv):
    data = lookup(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{publisher} | {source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
        print("{total} of {listed} entries | {timezone} | {currency} | {note}".format(**info))
        for row in data["results"]:
            print("\n" + row["service"])
            print(*row["details"], sep="\n")
            if row["service_url"]:
                print(row["service_url"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
