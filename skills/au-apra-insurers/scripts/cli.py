#!/usr/bin/env python3
"""Find entity names on an Australian APRA insurer register."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Australian Prudential Regulation Authority"
SOURCE = "https://www.apra.gov.au/registers"
TITLES = {"general": "general insurers", "life": "life insurers and friendly societies",
          "health": "private health insurers"}
SECTIONS = {
    "general": [
        ("Authorised to conduct new or renewal insurance business", ["Entity name"], None),
        ("Insurers only authorised to conduct run-off business", ["Insurer", "Year run-off commenced"], "run_off_year"),
        ("Revoked insurance authorisations (since 1 January 2002)", ["Revoked insurers", "Date of revocation"], "revoked"),
        ("Insurers deregistered under the Corporations Act 2001",
         ["Deregistered insurers", "Date of deregistration"], "deregistered"),
    ],
    "life": [("Life insurance companies", ["Entity name"], None), ("Friendly societies", ["Entity name"], None)],
}
WARNING = ("Dated register snapshot only. Current standing and policy cover unknown. "
           "Conditions may apply. Check linked notices and the source for full wording.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(fragment):
    text = html.unescape(re.sub(r"<[^>]*>", " ", fragment)).replace("\u200b", "")
    return " ".join(text.split())


def parts(tag, fragment):
    rows = re.findall(fr"<{tag}\b[^>]*>(.*?)</{tag}>", fragment, re.S)
    if len(rows) != len(re.findall(fr"<{tag}\b", fragment)) or len(rows) != fragment.count(f"</{tag}>"):
        raise ValueError(f"incomplete {tag}")
    return rows


def date(text):
    return datetime.strptime(text, "%d %B %Y").date()


def entity(cell):
    notices = []
    for attrs, body in re.findall(r"<a\b([^>]*)>(.*?)</a>", cell, re.S):
        href, = re.findall(r'href="([^"]+)"', attrs)
        url = urljoin(SOURCE, html.unescape(href))
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc not in {"www.apra.gov.au", "www.legislation.gov.au"}:
            raise ValueError("unexpected notice URL")
        notices.append(dict(text=clean(body), url=url))
    paragraphs = parts("p", cell)
    name = clean(paragraphs[0] if paragraphs else cell)
    if not name or len(notices) != len(parts("a", cell)) or (notices and not paragraphs):
        raise ValueError("missing entity or changed notice layout")
    return dict(name=name, notices=notices)


def section_rows(table, section, headers, event):
    header, *rows = parts("tr", table)
    if not rows or list(map(clean, parts("th", header))) != headers:
        raise ValueError(f"empty or changed section {section}")
    for row in rows:
        cells = parts("td", row)
        if len(cells) != len(headers):
            raise ValueError("unexpected register columns")
        item = entity(cells[0])
        item["section"] = section
        if event == "run_off_year":
            year = clean(cells[1])
            if not re.fullmatch(r"[12][0-9]{3}", year):
                raise ValueError("invalid run-off year")
            item[event] = year
        elif event:
            item[event] = date(clean(cells[1])).isoformat()
        yield item


def fund(table):
    fields = {}
    for row in parts("tr", table):
        key, = parts("th", row)
        value, = parts("td", row)
        if clean(key) in fields:
            raise ValueError("duplicate health fund field")
        fields[clean(key)] = clean(value)
    kind = fields["Membership type"]
    restriction = fields.get("Restriction")
    name = fields["Registered Name"]
    states = fields["States in which insurer operates"]
    if (kind not in ("Restricted Membership Insurer", "Open Membership Insurer") or not name or not states
            or (kind == "Restricted Membership Insurer") != bool(restriction)):
        raise ValueError("incomplete or conflicting membership details")
    return dict(name=name, membership=kind, states=states, restriction_text=restriction)


def parse(page, register):
    body, = parts("main", page)
    if ("List of registered " + TITLES[register] not in clean(body) or "Footnotes" not in parts("h2", body)):
        raise ValueError("wrong or incomplete register")
    empty_page.no_next_page(page)
    updated, = re.findall(r"<strong>Updated: ([^<]+)</strong>", body)
    stamp = date(updated)
    if stamp > datetime.now(timezone.utc).date() + timedelta(days=1):
        raise ValueError("future register date")
    tables = parts("table", body)
    if not tables:
        raise ValueError("no register tables")
    if register == "health":
        rows = [fund(t) for t in tables]
    else:
        rows = []
        chunks = re.split(r"<h2\b[^>]*>", body)
        sections = [clean(chunk.split("</h2>")[0]) for chunk in chunks if "<table" in chunk]
        expected = SECTIONS[register]
        if sections != [spec[0] for spec in expected] or len(tables) != len(expected):
            raise ValueError("missing or changed register sections")
        for table, spec in zip(tables, expected):
            rows.extend(section_rows(table, *spec))
    return stamp.isoformat(), rows


def run(argv):
    meta = provenance(SOURCE, OWNER, licence="CC BY 4.0 with exceptions")
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("register", choices=TITLES)
    parser.add_argument("name", help="case-insensitive phrase in registered entity name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.name)
        if not term:
            raise InvalidInput("Enter a registered name or part of one.")
        url = SOURCE + "/list-registered-" + TITLES[args.register].replace(" ", "-")
        meta["source_url"] = url
        page = nzfetch.fetch_text(url, allowed_hosts={"www.apra.gov.au"}, timeout=15, max_bytes=1500000, same_page=True)
        updated, rows = parse(page, args.register)
        hits = [r for r in rows if term in plain(r["name"])]
        meta = provenance(url, OWNER, licence="CC BY 4.0 with exceptions", latest_data=updated)
        meta.update(register=args.register, register_rows=len(rows), total=len(hits), paging_finished=True,
                    warning=WARNING, attribution="© Australian Prudential Regulation Authority 2024")
        if not hits:
            raise InvalidInput("No matching entity name in this snapshot. Registration unknown.")
        return result_envelope(hits, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify APRA register: {exc}", meta)


def main(argv):
    payload = run(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{meta['attribution']} · {meta['licence']} · updated {meta['latest_data']}")
        print(f"All {meta['total']} matching rows of {meta['register_rows']} · {WARNING}")
        for row in payload["results"]:
            print(row["name"], "·", row.get("section") or row["membership"])
            for key in ("run_off_year", "revoked", "deregistered", "states", "restriction_text"):
                if row.get(key):
                    print(" ", key.replace("_", " "), row[key])
            for link in row.get("notices", []):
                print(" ", link["text"], link["url"])
        print(f"{meta['source_url']} retrieved {meta['retrieved_at']}")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
