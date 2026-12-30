#!/usr/bin/env python3
"""Find numbered NZ Building Code clauses and their Current version PDFs."""
import unicodedata
import argparse
import html
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Ministry of Business, Innovation and Employment"
SITE = "https://www.building.govt.nz"
INDEX = SITE + "/building-code-compliance"
CODES = {f"{letter}{i}" for letter, count in zip("ABCDEFGH", (3, 2, 6, 2, 3, 9, 15, 1))
         for i in range(1, count + 1)}
NOTE = ("Page update date unknown. Only numbered clauses and MBIE's Current version section. "
        "Check version history for transitions. Applicability to a project is unknown.")

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(text).split())


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.building.govt.nz"}, timeout=12, max_bytes=1_000_000)
    if final not in (url, url + "/"):
        raise ValueError("Unexpected redirect away from the requested page.")
    page = body.decode("utf-8")
    if NEXT_LINK.search(page):
        raise ValueError("Unexpected pagination.")
    if page.count("</html>") != 1:
        raise ValueError("Incomplete HTML.")
    return page


def clauses(page, skipped):
    if "<h1>Building Code compliance</h1>" not in page:
        raise ValueError("Unexpected index.")
    cards = re.findall(r'<a(?: href="([^"]*)")? class="code-clause">(.*?)</a>',
                       page, re.S)
    if page.count('class="code-clause"') != len(cards):
        raise ValueError("Unexpected clause links.")
    rows = {}
    for position, (path, body) in enumerate(cards, 1):
        if path.startswith("/building-code-compliance/specific-buildings/"):
            continue
        text = re.search(r'<div class="clause-description"><strong class="clause">'
                         r'([^<]*)</strong>(.*?)</div>', body, re.S)
        title = clean(text[1]) if text else None
        about = clean(text[2]) if text and "<" not in text[2] else None
        keys = re.findall(r'<div class="code-icon">([a-z][0-9]+)</div>', body)
        if len(keys) != 1:
            skipped.append(dict(position=position, title=title, reason="Unreadable clause number."))
            continue
        code = keys[0].upper()
        if code in rows or code not in CODES:
            raise ValueError("Repeated or unknown clause.")
        url = SITE + path if re.fullmatch(r"/building-code-compliance/[a-z0-9/-]+", path) else None
        rows[code] = dict(clause=code, title=title or None, summary=about or None, url=url)
    links = [r["url"] for r in rows.values() if r["url"]]
    if len(rows) + len(skipped) != len(CODES) or not links or len(set(links)) != len(links):
        raise ValueError("Incomplete or changed numbered clause index.")
    return rows


def clause_link(page, code):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    links = re.findall(r'<a href="(https?://www\.legislation\.govt\.nz/regulation/public/1992/0150/latest/'
                       r'(?:whole|DLM\d+)\.html#DLM\d+)" class="button">\s*Read [Cc]lause '
                       + re.escape(code) + r' of the Building Code\s*</a>', page)
    return links[0] if len(links) == 1 else None


def documents(page, code):
    heading, = re.findall(r"<h1>([^<]+)</h1>", page)
    if not clean(heading).startswith(code + " "):
        raise ValueError("Different clause returned.")
    marker = '<h3 class="border-bottom">Current version</h3>'
    # The general provisions have a clause referral in place of the PDF column.
    if code in {"A1", "A2", "A3"} and not re.search(r"Current version|Version history|block-document-links", page, re.I):
        link = clause_link(page, code)
        if link and f'<p class="h2 title">Clause {code} — ' in page:
            return None, [dict(clause=code, title=clean(heading), legislation_url=link,
                               pdf_url=None, effective_on=None, replacement_pages=[])], []
    if page.count(marker) != 1:
        raise ValueError("No unique Current version section for this clause.")
    section, end, _ = page.split(marker)[1].partition("<!-- END layout-col")
    if not end or re.search(r"<h[1-6]", section, re.I):
        raise ValueError("Cannot separate current and past documents.")
    history, = set(re.findall(r'href="(/building-code-compliance/[a-z0-9/-]+)">'
                              r'<span class="icon-angle-right"></span>Version history</a>', page))
    section = re.sub(r"<!--.*?-->", "", section, flags=re.S)
    opening = '<ul class="block-document-links">'
    intro, *blocks = section.split(opening)
    if not blocks or re.search(r"<(?:a|li|ul)\b|</ul>", intro):
        raise ValueError("Missing or changed Current version documents.")
    counts = Counter(re.findall(r'href="([^"]+)"', section))
    rows, skipped = [], []
    for position, block in enumerate(blocks, 1):
        # G15 has a tip box after the final list.
        body, closing, tail = block.rpartition("</ul>")
        if (not closing or body.count("<ul") != body.count("</ul>")
                or re.search(r"<(?:a|li|ul)\b", tail, re.I)):
            raise ValueError("Unbalanced Current version document lists or stray links.")
        block = body.lstrip() + closing
        try:
            rows.append(document(block, code, counts))
        except ValueError as exc:
            title = re.search(r'<span class="title-text">([^<]+)</span>', block.split("<ul")[0])
            skipped.append(dict(position=position, title=clean(title[1]) if title else None, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable Current version documents.")
    return SITE + history, rows, skipped


def document(block, code, counts):
    link = (r'<a href="(/assets/Uploads/[a-zA-Z0-9_/-]+\.(?i:pdf))">\s*'
            r'<span class="icon-pdf"></span>\s*<span class="title-text">([^<]+)</span>\s*'
            r'<span class="meta">\[PDF ([^<]+)\]</span>\s*')
    match = re.fullmatch(
        r'<li class="large">\s*' + link +
        r'<span class="date">Effective on ([^<]+)</span>\s*</a>\s*'
        r'(?:<ul>((?:(?!</?ul\b).)*)</ul>\s*)?</li>\s*</ul>', block, re.S)
    if not match:
        raise ValueError("Changed document markup or link.")
    path, title, size, stamp, nested = match.groups()
    if counts[path] != 1 or not clean(title):
        raise ValueError("Repeated PDF or missing title.")
    day = datetime.strptime(clean(stamp), "%d %B %Y").date()
    if day > nztime.now().date():
        raise ValueError("Future effective date.")
    replacements = []
    if nested is not None:
        child = re.compile(r'<li>\s*' + link + r'</a>\s*</li>')
        links = child.findall(nested)
        if not links or child.sub("", nested).strip():
            raise ValueError("Incomplete replacement page list.")
        for extra_path, extra_title, extra_size in links:
            if counts[extra_path] != 1 or not clean(extra_title).casefold().endswith("replacement pages"):
                raise ValueError("Repeated or unexpected nested document.")
            replacements.append(dict(title=clean(extra_title), pdf_url=SITE + extra_path,
                                     pdf_size=clean(extra_size), effective_on=None))
    return dict(clause=code, title=clean(title), effective_on=day.isoformat(), pdf_url=SITE + path,
                pdf_size=clean(size), replacement_pages=replacements)


def run(argv):
    url = INDEX
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("command", choices=["clauses", "documents"])
        parser.add_argument("query", nargs="?")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        query = args.query.strip() if args.query is not None else None
        docs = args.command == "documents"
        term = re.sub(r"^(?:clause )?([a-h]) ?(\d+)\b", r"\1\2", plain(query))
        if (query is not None and not term) or (docs and term.upper() not in CODES):
            raise Invalid("Give a non-empty topic or an exact clause code for documents.")
        skipped = []
        index = clauses(fetch(INDEX), skipped)
        issues = [dict(clause=k, missing=[f for f in ("title", "summary", "url") if not r[f]])
                  for k, r in index.items() if not all(r.values())]
        issues.extend(dict(clause=k, missing=["number"]) for k in sorted(CODES - index.keys()))
        licence = "Crown copyright, CC BY 4.0 unless indicated"
        meta = provenance(INDEX, OWNER, licence=licence)
        if docs:
            code = term.upper()
            if code not in index or not index[code]["url"]:
                raise ValueError(f"Unverified link for {code}.")
            url = index[code]["url"]
            page = fetch(url)
            history, rows, skipped = documents(page, code)
            meta = provenance(url, OWNER, licence=licence)
            meta.update(section="Current version" if history else "Building Code clause",
                        version_history_url=history, legislation_url=clause_link(page, code))
            if history:
                meta.update(latest_data=max(r["effective_on"] for r in rows),
                            date_basis="Most recent verified effective date, NZ calendar")
        else:
            rows = list(index.values())
            if query:
                # Unnumbered cards remain index issues, never confirmed matches.
                skipped = []
                if re.fullmatch(r"[a-z][0-9]+", term):
                    rows = [r for r in rows if r["clause"] == term.upper()]
                else:
                    rows = [r for r in rows if term in plain(" ".join(filter(None, (r["clause"], r["title"], r["summary"]))))]
            skipped.extend(dict(clause=r["clause"], title=r["title"], reason="Unverified clause link.")
                           for r in rows if not r["url"])
            rows = [r for r in rows if r["url"]]
            if not rows:
                if skipped:
                    raise ValueError("No verifiable link for matching clauses.")
                if issues:
                    names = ", ".join(item["clause"] for item in issues)
                    raise Invalid(f"No match in readable index text. Incomplete entries: {names}.")
                raise Invalid("No matching clause in the numbered index.")
            meta.update(index_total=len(CODES), query=query)
        meta.update(partial=bool(skipped or issues), index_issues=issues, index_issue_count=len(issues),
                    skipped_count=len(skipped), skipped=skipped)
        meta.update(total=len(rows) + len(skipped), returned=len(rows), paging_complete=True, page_updated=None, note=NOTE)
        return result_envelope(rows, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify MBIE clause data: {exc}", provenance(url, OWNER))


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']} | {meta['returned']} of {meta['total']} results")
        print(NOTE)
        if meta["index_issues"]:
            print("Partial index. Missing fields", meta["index_issues"])
        if meta["skipped"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"])
        if meta.get("legislation_url"):
            print("Building Code clause", meta["legislation_url"])
        if meta.get("version_history_url"):
            print("Version history", meta["version_history_url"])
        for row in out["results"]:
            if "legislation_url" in row:
                print(row["title"], "| MBIE links to the clause without a Current version PDF list.")
            elif "pdf_url" in row:
                print("{clause} | {title} | effective {effective_on} NZ | PDF {pdf_size} | {pdf_url}".format(**row))
                for extra in row["replacement_pages"]:
                    print("  {title} | separate effective date unknown | PDF {pdf_size} | {pdf_url}".format(**extra))
            else:
                print(row["clause"], row["title"] or "Title unknown", row["summary"] or "Summary unknown",
                      row["url"], sep=" | ")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
