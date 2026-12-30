#!/usr/bin/env python3
"""Read one NZ supplier's published boil water notices. No safety determination."""
import argparse
from datetime import datetime
import html
import json
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote, urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "kaikoura-hurunui": ("Kaikōura Hurunui Water Services", "https://khws.co.nz/boil-water-notices/", "Boil Water Notices"),
    "mackenzie": ("Mackenzie District Council", "https://www.mackenzie.govt.nz/services/water/water-alerts", "Water Alerts"),
    "ashburton": ("Ashburton District Council", "https://www.ashburtondc.govt.nz/services/water-services/projects-and-information/maintenance-shutdowns%2C-restrictions-and-notices",
                  "Water restrictions, maintenance shutdowns and notices"),
    "tararua": ("Tararua District Council", "https://www.tararuadc.govt.nz/services/water-and-wastewater/boil-water-notices", "Boil Water Notices"),
}
NOTE = ("Published entries only. Current status, water safety and address coverage unknown. Pages can be stale. "
        "An empty section statement applies only to its heading. Not a complete set of public health alerts. "
        "Times as printed in the New Zealand context (Pacific/Auckland).")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).replace("\u200b", "").split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fold(value):
    name = plain(value).removesuffix(" district council").removesuffix(" district")
    if name in ("kaikoura", "hurunui", "kaikoura and hurunui", "kaikoura hurunui water services"):
        return "kaikoura-hurunui"
    return name.replace(" ", "-")


def require(condition):
    if not condition:
        raise ValueError("Unexpected or incomplete notice section")


def block(title, body, url):
    text = clean(body)
    links = [urljoin(url, html.unescape(link)) for link in re.findall(r'<a\b[^>]*?href="([^"]+)"', body)]
    require(text and "\ufffd" not in text and "boil" in text.casefold() and len(links) == body.count("<a ") == body.count("</a>")
            and all(link.startswith("https://") for link in links)
            and not re.search(r"<(?:img|table|iframe|script)\b", body, re.I)
            and len(re.findall(r"<p\b", body)) == body.count("</p>"))
    return dict(heading=title, text=text, links=links)


def schemes(body, today, skipped):
    label = "Current Boil Water Notices"
    before, table = body.split("<table>")
    require(label in clean(before) and "Boil water notices are in place for the following supplies" in clean(before)
            and body.count("</table>") == body.count("<table") == 1)
    content, after = table.split("</table>")
    require(clean(after).startswith("Why issue a boil water notice?"))
    rows = re.findall(r"<tr>(.*?)</tr>", content, re.S)
    require(2 <= len(rows) == content.count("<tr") == content.count("</tr>") and clean(content) == clean(" ".join(rows)))
    records = []
    for i, row in enumerate(rows):
        values = [clean(cell) for cell in re.findall(r"<td>(.*?)</td>", row, re.S)]
        complete = (len(values) == row.count("<td") == row.count("</td>") == 4 and all(values)
                    and clean(row) == " ".join(values) and "\ufffd" not in row)
        if not i:
            require(complete and values == ["Date", "Affected Area", "Type of Notice", "Time"])
            continue
        try:
            require(complete)
            stamp, area, kind, time = values
            day = datetime.strptime(stamp, "%d/%m/%Y").date()
            require(day <= today and re.fullmatch(r"(?:[01]\d|2[0-3]):?[0-5]\d", time))
        except ValueError:
            skipped.append(f"row {i} ({clean(row) or 'unknown supply'})")
            continue
        records.append(dict(heading=label, date=day.isoformat(), affected_area=area, notice_type=kind, time=time))
    return records


def mackenzie(body, url, statements, skipped):
    ongoing, temporary = re.findall(r'<h3 id="boil-water-notices-(?:ongoing|temporary)">'
                                    r'(.*?)</h3>(.*?)<p style="text-align: right"><a href="#top">Return to top'
                                    r'.*?</a></p><hr />', body, re.S)
    require(ongoing[0] == "Boil Water Notices - Ongoing" and temporary[0] == "Boil Water Notices - Temporary")
    start = body.index('<h3 id="boil-water-notices-ongoing">')
    end = body.index('<h3 id="current-water-restrictions">')
    section = body[start:end]
    require(clean(section) == " ".join((clean(title) + " " + clean(part)).strip() + " Return to top ↑"
                                       for title, part in (ongoing, temporary)))
    results = []
    for title, part in (ongoing, temporary):
        pieces = re.split(r"<h5>(.*?)</h5>", part, flags=re.S)
        if len(pieces) == 1:
            require(title.endswith("Temporary") and
                    part.strip() == "<p>There are no temporary Boil Water Notices in place at this time.</p>")
            statements.append(clean(part))
            continue
        require(not clean(pieces[0]) and part.count("<h5") == len(pieces[1::2]))
        for heading, content in zip(pieces[1::2], pieces[2::2], strict=True):
            name = clean(heading)
            try:
                require(name.startswith("Boil Water Notice: ") and "Water Supply Advisory" in clean(content)
                        and "\ufffd" not in heading + content)
                entry = block(title, content, url)
            except ValueError:
                skipped.append(f"{title} ({name or 'unknown supply'})")
                continue
            entry.update(title=name, affected_area=name.removeprefix("Boil Water Notice: "))
            lines = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", content, re.S)]
            for prefix, field in (("Water Supply Advisory ", "advisory_date"), ("Updated ", "updated")):
                dates = [line[len(prefix):] for line in lines if line.startswith(prefix)]
                if len(dates) == 1:
                    try:
                        datetime.strptime(dates[0], "%B %Y")
                    except ValueError:
                        continue
                    entry[field] = dates[0]
            results.append(entry)
    return results


class NoticeGuard(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if any(k == "rel" and v and "next" in v.casefold().split() for k, v in attrs):
            raise ValueError("Unexpected pagination")
        fields = dict(attrs)
        if tag in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                   "meta", "param", "source", "track", "wbr"}:
            return
        if (self.hidden or "hidden" in fields or fields.get("aria-hidden") == "true"
                or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", fields.get("style") or "", re.I)):
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if self.hidden and data.strip().startswith(("There are currently no Boil", "There are no temporary Boil")):
            raise ValueError("Hidden absence message")


def parse(page, key, now):
    document = empty_page.read(page)
    guard = NoticeGuard()
    guard.feed(page)
    guard.close()
    _, url, title = SOURCES[key]
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "<!-- hidden -->", page, flags=re.I | re.S)
    visible = clean(page)
    # A water shutdown in the restrictions section is not a website outage.
    require(page.count("</html>") == 1
            and not re.search(r"(?<!water )unavailable|under maintenance|unable to load|failed to load", visible, re.I)
            and not re.search(r'class="[^"]*pagin', page, re.I))
    headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    require(headings and all(clean(h) == title for h in headings))
    body = page[page.rindex("<h1"):]
    statements, skipped = [], []
    if key == "kaikoura-hurunui":
        return None, schemes(body, now.date(), skipped), statements, skipped
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    require(modified.tzinfo is not None and modified <= now)
    if key == "mackenzie":
        records = mackenzie(body, url, statements, skipped)
    elif key == "tararua":
        require(page.count("<h2>Current Boil Water Notices:</h2>") == 1
                and page.count("<h2>Previous Boil Water Notice:</h2>") == 1)
        current, = re.findall(r"<h2>Current Boil Water Notices:</h2>(.*?)<h2>Previous Boil Water Notice:</h2>", body, re.S)
        if current.strip() == "<p><strong>There are currently no Boil Water Notice issued</strong></p><hr />":
            records = []
            statements.append(clean(current))
        else:
            require(not re.search(r"\bno (?:current |active )?boil water|currently no", plain(clean(current)))
                    and "<!--" not in current)
            records = [block("Current Boil Water Notices", current, url)]
    else:
        section, = re.findall(r'<h2 id="link0">Boil water notices</h2>(.*?)<p><strong>Current restrictions</strong>', body, re.S)
        intro, entries = section.split("Current boil water notices are in place for:")
        require("boil water" in clean(intro).lower() and "boil water" in clean(entries).lower())
        records = [block("Boil water notices", section, url)]
        areas = re.findall(r"<strong>([^<]+)</strong>", entries)
        if len(areas) == 1 and clean(areas[0]):
            area = clean(areas[0])
            single = re.fullmatch(re.escape(area) + r"\s*[-–—]\s*((?:permanent|temporary|precautionary) boil water notice)\.?",
                                  clean(entries), re.I)
            if single:
                records[0].update(affected_area=area, notice_type=single[1])
    if statements:
        require("unavailable" not in visible.casefold())
        require("\ufffd" not in page or skipped)
        displayed = document.lines()
        require(all(displayed.count(statement) == 1 for statement in statements))
    return stamp, records, statements, skipped


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={urlsplit(url).hostname}, timeout=18, max_bytes=1_000_000,
        expect_json=False)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.hostname != requested.hostname
            or unquote(received.path).removesuffix("/") != unquote(requested.path).removesuffix("/")
            or received.query):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("supplier", choices=SOURCES, type=fold)
    parser.add_argument("--json", action="store_true")
    owner, url, _ = SOURCES["kaikoura-hurunui"]
    try:
        args = parser.parse_args(argv)
        owner, url, _ = SOURCES[args.supplier]
        page = fetch_page(url)
        edited, records, statements, skipped = parse(page, args.supplier, datetime.now(NZ))
        rights = ("No open licence identified." if args.supplier == "kaikoura-hurunui" else
                  f"© {owner}. Personal non-commercial use subject to council terms.")
        meta = provenance(url, owner, latest_data=edited, licence=rights)
        warning = NOTE
        if statements:
            section = " Boil Water Notices - Temporary:" if args.supplier == "mackenzie" else ""
            warning += section + " None listed. Water safety unknown."
        if skipped:
            warning += f" Incomplete. Skipped {len(skipped)}: " + " | ".join(skipped)
        for statement in statements:
            warning += " " + statement
        meta.update(total=len(records) + len(skipped), returned=len(records), paging_complete=True, warning=warning,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, statements=statements,
                    date_basis="Page modification only. Notice dates where printed." if edited else
                    "Page edit unknown. Individual dates and times as listed.",
                    units="table rows" if not edited else "notice blocks")
        if skipped and not records:
            return error_envelope(6, "Cannot verify notices. " + warning, meta)
        return result_envelope(records, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify boil water notices: {exc}. Water safety unknown.", provenance(url, owner))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['publisher']} · {meta['returned']} of {meta['total']} {meta['units']} on one page")
        print(meta["licence"])
        print(meta["warning"], meta["date_basis"], meta.get("latest_data", ""))
        for r in data["results"]:
            print(r["heading"])
            if "date" in r:
                print(r["affected_area"], r["notice_type"], r["date"], r["time"], sep=" | ")
            else:
                print(r.get("title", ""), r["text"], *r["links"], sep="\n")
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
