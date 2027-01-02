#!/usr/bin/env python3
"""Read the Ministry of Education's teaching scholarships, study awards and sabbaticals."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import webpage
from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402

HOST = "workforce.education.govt.nz"
ROOT = "https://workforce.education.govt.nz"
PUBLISHER = "Ministry of Education (Education Workforce)"
LICENCE = "CC BY 3.0 NZ unless the page says otherwise"
GROUPS = {
    "student-teachers": ROOT + "/becoming-teacher-new-zealand/become-teacher-scholarships/teachnz-scholarships",
    "teachers": ROOT + "/current-teachers/sabbaticals-study-awards-and-study-grants",
    "principals": ROOT + "/principals-and-schools/professional-development-and-support-principals/sabbaticals-and-study-awards-principals",
}
NOTICE = ("Published facts only. The award year is not the application year. "
          "Yearly and whole-of-study allowances differ. FTTE places are not numbers of people.")
# Personal stories, contact people and page furniture are left out.
LEFT_OUT = re.compile(r"past .*(story|stories)|contact us", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
DAY = r"(\d{1,2}) ([A-Z][a-z]+)(?: (\d{4}))?"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    text = unicodedata.normalize("NFKD", text)
    text = re.sub("['\u2018\u2019\u02bb\u02bc]", "", "".join(c for c in text if not unicodedata.combining(c)))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


def iso(day, month, year):
    for style in ("%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(f"{day} {month} {year}", style).date().isoformat()
        except ValueError:
            pass
    return None


def one_date(text):
    found = re.fullmatch(DAY, text.strip())
    return iso(*found.groups()) if found and found[3] else None


def span(text):
    """The two dates of '3 August to 31 August 2026', or None for each that is not plain."""
    found = re.fullmatch(DAY + r"\s*(?:to|[-\u2013])\s*" + DAY, text.strip())
    if not found or not found[6]:
        return None, None
    opens, closes = iso(found[1], found[2], found[3] or found[6]), iso(found[4], found[5], found[6])
    return (opens, closes) if opens and closes and opens <= closes else (None, None)


def fetch(url):
    body, _, _ = nzfetch.fetch_bytes(url, accept="text/html,*/*;q=0.8", expect_json=False, timeout=15,
                                     allowed_hosts={HOST}, max_bytes=3_000_000, same_page=True)
    return webpage.parse(body.decode("utf-8", "replace"))


def main_part(page):
    main = page.first("main")
    title = main and main.first("h1")
    if not title or not title.text():
        raise ValueError("The page has no main title")
    return main, title.text()


def updated(main):
    box = main.first(cls="content__date")
    found = box and re.search(r"Last updated (.+)", box.text())
    return one_date(found[1]) if found else None


def directory(page):
    """The programmes linked from one directory page, in page order."""
    main, _ = main_part(page)
    found = []
    for card in main.all(cls="paragraph--type--callout-block"):
        link, title = card.first("a"), card.first(cls="callout__title")
        if link:
            found.append((title.text() if title else "", link.attrs.get("href"), card.first(cls="callout__body")))
    related = {id(n) for box in main.all(cls="something_specific__wrapper") for n in box.walk()}
    for link in main.all("a", "featured-article"):
        title = link.first(cls="featured-article__title")
        if id(link) not in related:
            found.append((title.text() if title else "", link.attrs.get("href"), link.first(cls="featured-article__summary")))
    if not found:
        raise ValueError("No programmes found on the directory page")
    rows, seen, missing = [], set(), []
    for name, href, summary in found:
        if not name or not (href or "").strip():
            missing.append(name or href or "unnamed programme")
            continue
        url = urljoin(ROOT, href)
        if url not in seen:
            seen.add(url)
            rows.append({"name": name, "summary": summary.text() if summary else None, "url": url})
    return rows, updated(main), missing


def table(node):
    """A published table as {heading: ..., values: [[label, value], ...]} for each row."""
    rows = []
    for row in node.all(cls="paragraph--type--custom-table-row"):
        heading = row.first(cls="field--name-field-row-heading")
        values = []
        for value in row.all(cls="paragraph--type--custom-table-value"):
            label, text = value.first(cls="field--name-field-value"), value.first(cls="field--name-field-sub-value")
            label, text = label.text() if label else "", text.text() if text else None
            if text and EMAIL.search(text):
                text = "Contact omitted, see the page"
            if label or text:
                values.append([label, text])
        rows.append({"heading": heading.text() if heading else None, "values": values})
    return rows


def pieces(node, inside=None):
    """Headings, text and tables of the page body, in order."""
    for kid in node.kids:
        if not isinstance(kid, webpage.Node):
            continue
        if "paragraph--type--custom-table" in kid.classes:
            yield "table", table(kid)
        elif "paragraph--type--video" in kid.classes or kid.tag in webpage.HIDDEN:
            continue
        elif kid.tag in ("h2", "h3"):
            yield "heading", kid.text()
        elif "paragraph--type--callout-block" in kid.classes:
            yield "callout", [line for line in kid.lines() if line != "launch"]
        elif kid.tag in ("p", "li", "h4", "h5", "blockquote") or "field--name-field-accordion-summary" in kid.classes:
            for line in kid.lines():
                yield "text", line
        else:
            yield from pieces(kid)


def programme(page):
    """One programme page: its rounds, notices, amounts and text."""
    main, title = main_part(page)
    body = main.first(cls="field--name-field-anchor-paragraphs")
    if body is None:
        raise ValueError("The programme page has no body")
    sections, rounds, bonding, callouts = [], [], [], []
    part = {"heading": None, "text": []}
    for kind, value in pieces(body):
        if kind == "heading":
            part = {"heading": value, "text": []}
            sections.append(part)
        elif kind in ("text", "callout"):
            if part not in sections:
                sections.append(part)
            lines = [value] if kind == "text" else value
            if kind == "callout" and "application" in (part["heading"] or "").casefold():
                callouts.extend(lines)
            part["text"].extend(EMAIL.sub(lambda m: m[0] if m[0].endswith("@education.govt.nz") else "[email omitted]", x)
                                for x in lines)
        else:
            for row in value:
                labels = {label.casefold() for label, _ in row["values"]}
                key_facts = (part["heading"] or "").casefold().startswith("key ")
                if key_facts or any("application period" in label for label in labels):
                    rounds.append(award_round(row))
                elif row["values"]:
                    if "bonding" in (part["heading"] or "").casefold():
                        bonding.append(row)
                    else:
                        part.setdefault("tables", []).append(row)
    sections = [s for s in sections if (s["text"] or s.get("tables")) and not LEFT_OUT.search(s["heading"] or "")]
    if not sections:
        raise ValueError("The programme page has no text")
    lines = [line for s in sections for line in s["text"]]
    about = [line for line in lines if re.search(r"applications?\b.*\b(open|clos)|\b(open|clos)\w*\b.*\bapplications?", line, re.I)]
    return {
        "page_title": title,
        "page_last_updated": updated(main),
        "application_notices": list(dict.fromkeys([*callouts, *about])),
        "rounds": rounds,
        "amounts_as_published": list(dict.fromkeys(line for line in lines if "$" in line)),
        "bonding": bonding,
        "sections": sections,
    }


def award_round(row):
    facts = {}
    for label, value in row["values"]:
        facts[label] = f"{facts[label]}; {value}" if label in facts else value
    year = re.search(r"\b(20\d\d)$", row["heading"] or "")
    out = {"title": row["heading"], "award_year": int(year[1]) if year else None,
           "applications_open": None, "applications_close": None, "facts": facts}
    for label, value in facts.items():
        name = label.casefold()
        if not value or "application period" not in name:
            continue
        if "opening" in name:
            out["applications_open"] = one_date(value)
        elif "closing" in name:
            out["applications_close"] = one_date(value)
        else:
            out["applications_open"], out["applications_close"] = span(value)
    return out


def fetchable(url):
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.hostname == HOST


def failure(exc):
    return {"reason": str(exc), "code": 4 if isinstance(exc, nzfetch.Blocked) else 5 if isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply) else 6,
            "retry_after": getattr(exc, "retry_after", None)}


class SourceError(Exception):
    def __init__(self, failed):
        super().__init__("; ".join(dict.fromkeys(f"{f['name']}: {f['reason']}" for f in failed)))
        self.code = max((f["code"] for f in failed), key=(4, 5, 6).index)
        self.retry_after = next((f["retry_after"] for f in failed if f["retry_after"]), None)


def read_groups(groups):
    rows, failed, dates = [], [], []
    for group in groups:
        try:
            listed, day, missing = directory(fetch(GROUPS[group]))
        except (nzfetch.FetchError, ValueError) as exc:
            failed.append({"name": f"{group} directory", "url": GROUPS[group], **failure(exc)})
            continue
        failed.extend({"name": name, "url": GROUPS[group], "reason": "missing programme name or link",
                       "code": 6, "retry_after": None} for name in missing)
        dates.append(day)
        rows.extend({"group": group, **row} for row in listed)
    if not rows:
        raise SourceError(failed)
    return rows, failed, dates


def envelope(rows, failed, dates, url, **extra):
    dates = [d for d in dates if d]
    info = provenance(url, PUBLISHER, licence=LICENCE, latest_data=max(dates) if dates else None)
    info.update(returned=len(rows), partial=bool(failed), skipped=len(failed),
                skipped_items=[{k: f[k] for k in ("name", "url", "reason")} for f in failed], notice=NOTICE, **extra)
    return result_envelope(rows, info)


def list_programmes(args):
    groups = [args.group] if args.group else list(GROUPS)
    rows, failed, dates = read_groups(groups)
    return envelope(rows, failed, dates, GROUPS[groups[0]], directories=[GROUPS[g] for g in groups])


def details(rows, failed, keep_sections):
    out = []
    for position, row in enumerate(rows):
        if not fetchable(row["url"]):
            failed.append({"name": row["name"], "url": row["url"], "reason": "published on another site", "code": 5, "retry_after": None})
            continue
        try:
            found = programme(fetch(row["url"]))
        except (nzfetch.FetchError, ValueError) as exc:
            failed.append({"name": row["name"], "url": row["url"], **failure(exc)})
            if isinstance(exc, nzfetch.RateLimited):
                failed.extend({"name": r["name"], "url": r["url"], "reason": "not read after the site asked to slow down",
                               "code": 4, "retry_after": exc.retry_after} for r in rows[position + 1:])
                break
            continue
        if not keep_sections:
            found.pop("sections")
        out.append({**row, **found})
    if not out:
        raise SourceError(failed)
    return out


def rounds(args):
    rows, failed, _ = read_groups([args.group])
    out = details(rows, failed, False)
    return envelope(out, failed, [r["page_last_updated"] for r in out], GROUPS[args.group], listed=len(rows))


def show(args):
    want = plain(args.name)
    if not want:
        raise InputError("Give a programme name, or part of one")
    rows, failed, _ = read_groups(list(GROUPS))
    exact = [r for r in rows if plain(r["name"]) == want]
    loose = [r for r in rows if all(f" {w}" in f" {plain(r['name'])}" for w in want.split())]
    found = exact or loose
    if not found:
        if failed:
            raise SourceError(failed)
        raise InputError(f"No programme matches {args.name!r}. Listed: " + "; ".join(r["name"] for r in rows))
    if len(found) > 1:
        raise InputError(f"{args.name!r} matches several programmes: " + "; ".join(f"{r['name']} ({r['group']})" for r in found))
    out = details(found, failed, True)
    return envelope(out, failed, [r["page_last_updated"] for r in out], found[0]["url"],
                    other_matches=[f"{r['name']} ({r['group']})" for r in loose if r not in found])


def build_parser():
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    item = sub.add_parser("list", help="names and links of every programme", allow_abbrev=False)
    item.add_argument("--group", choices=GROUPS)
    item.set_defaults(run=list_programmes)
    item = sub.add_parser("rounds", help="places, amounts and application dates for one group", allow_abbrev=False)
    item.add_argument("group", choices=GROUPS)
    item.set_defaults(run=rounds)
    item = sub.add_parser("show", help="everything published about one programme", allow_abbrev=False)
    item.add_argument("name", help="programme name or part of it")
    item.set_defaults(run=show)
    for item in sub.choices.values():
        item.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def run(argv):
    try:
        args = cli_args.parse(build_parser(), argv)
        return args.run(args)
    except InputError as exc:
        code, message, wait = 2, str(exc), None
    except SourceError as exc:
        code, message, wait = exc.code, ("" if exc.code == 6 else "network error: ") + str(exc), exc.retry_after
    return error_envelope(code, message, provenance(GROUPS["student-teachers"], PUBLISHER), retry_after=wait)


def show_text(result):
    info = result["meta"]
    print(f"{PUBLISHER} | {info['source_url']} | retrieved {info['retrieved_at']}")
    if info["partial"]:
        print(f"PARTIAL: {info['skipped']} not read")
        for item in info["skipped_items"]:
            print(f"  {item['name']}: {item['reason']} {item['url']}")
    print(info["notice"])
    if info.get("other_matches"):
        print("Also matches: " + "; ".join(info["other_matches"]))
    for row in result["results"]:
        print(f"\n{row['name']} ({row['group']})\n  {row['url']}")
        if "rounds" not in row:
            print(f"  {row['summary'] or ''}")
            continue
        print(f"  Page last updated: {row['page_last_updated'] or 'not stated'}")
        for item in row["rounds"]:
            print(f"  {item['title']}")
            for label, value in item["facts"].items():
                print(f"    {label}: {value}")
        if not row["rounds"]:
            print("  No key-facts table on the page")
        for label, key in (("Notice", "application_notices"), ("Amount", "amounts_as_published")):
            for line in row[key]:
                print(f"  {label}: {line}")
        for item in row["bonding"]:
            print("  Bonding: " + "; ".join(f"{a}: {b}" for a, b in item["values"]))
        for part in row.get("sections", []):
            print(f"\n  ## {part['heading'] or 'Introduction'}")
            for line in part["text"]:
                print(f"  {line}")
            for item in part.get("tables", []):
                print(f"  {item['heading']}")
                for label, value in item["values"]:
                    print(f"    {label}: {value}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    result = run(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif error:
        print(error["message"] + (f" (retry after: {error['retry_after']})" if error.get("retry_after") else ""), file=sys.stderr)
    else:
        show_text(result)
    return error["code"] if error else 0


if __name__ == "__main__":
    raise SystemExit(main())
