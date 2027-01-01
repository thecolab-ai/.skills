#!/usr/bin/env python3
"""Browse MBIE exempt work guidance by guide chapter or numbered section."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Ministry of Business, Innovation and Employment"
SITE = "https://www.building.govt.nz"
ROOT = ("/projects-and-consents/planning-a-successful-build/scope-and-design/check-if-you-need-consents/"
        "building-work-that-doesnt-need-a-building-consent/technical-requirements-for-exempt-building-work")
INDEX = SITE + ROOT
LICENCE = "Crown copyright, CC BY 4.0 unless indicated"
NOTE = ("MBIE Schedule 1 guidance only. A guide section number differs from the exemption reference. "
        "Check the linked source for changes and related notes. Project applicability, current law, "
        "Building Code compliance and planning requirements are not determined.")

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
    value = " ".join(html.unescape(text).split())
    if not value:
        raise ValueError("Empty guidance field.")
    return value


def one(pattern, text):
    values = re.findall(pattern, text, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated guidance field.")
    return values[0]


def date(text):
    value = datetime.strptime(clean(text), "%d %B %Y").date()
    if value > nztime.now().date():
        raise ValueError("Future update date.")
    return value.isoformat()


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.building.govt.nz"}, timeout=12, max_bytes=1_000_000)
    if final not in (url, url + "/"):
        raise ValueError("Unexpected redirect away from the requested page.")
    page = body.decode("utf-8")
    if NEXT_LINK.search(page):
        raise ValueError("Unexpected pagination.")
    if page.count("</html>") != 1 or "\ufffd" in page:
        raise ValueError("Incomplete HTML.")
    return page


def chapters(page, skipped):
    if "<h1>Exempt building work guidance</h1>" not in page:
        raise ValueError("Unexpected guide index.")
    body = one(r"<h2>All building work [^<]+ under Schedule 1 of the Building Act 2004</h2>\s*<ol>(.*?)</ol>", page)
    items = re.findall(r"<li>(.*?)</li>", body, re.S)
    if body.count("<li") != len(items) or len(items) != 15:
        raise ValueError("Incomplete Schedule 1 index.")
    rows = []
    for position, item in enumerate(items, 1):
        link = re.fullmatch(r'<a href="(' + ROOT + r'/([0-9]+)-[a-z0-9-]+)">([^<]+)</a>', item)
        if not link or not html.unescape(link[3]).strip():
            skipped.append(dict(source="index", chapter=str(position), title=re.sub("<[^>]+>", "", item).strip() or None,
                                reason="Unreadable chapter link."))
            continue
        path, number, title = link.groups()
        if number != str(position):
            raise ValueError("Nonsequential Schedule 1 index.")
        rows.append(dict(chapter=number, title=clean(title), url=SITE + path))
    if not rows:
        raise ValueError("No verifiable chapters.")
    return rows


def contents(page, chapter, skipped):
    number = chapter["chapter"]
    if not clean(one(r"<h1>([^<]+)</h1>", page)).startswith(number + ". "):
        raise ValueError("Unexpected chapter.")
    nav = one(r'<nav class="nav-in-this-document">(.*?)</nav>', page)
    items = re.findall(r"<li>(.*?)</li>", nav, re.S)
    if not items or len(items) != nav.count("<li") or len(items) != nav.count("</li>"):
        raise ValueError("Incomplete chapter contents.")
    rows = []
    expected = 1
    for position, item in enumerate(items, 1):
        link = re.fullmatch(r'\s*<a href="(' + re.escape(chapter["url"][len(SITE):]) + r'/([a-z0-9-]+))">\s*'
                            r'<h3 class="title"><span class="icon-angle-right"></span>([^<]+)</h3>.*?</a>\s*',
                            item, re.S)
        if not link or not html.unescape(link[3]).strip() or item.count("<a ") != 1:
            heading = re.search(r'<h3[^>]*>(.*?)</h3>', item, re.S)
            name = re.sub("<[^>]+>", "", heading[1]).strip() if heading else ""
            note = name.startswith("Notes ") or "/notes-" in item
            skipped.append(dict(source="contents", position=position, title=name or None,
                                section=None if note else f"{number}.{expected}", reason="Unreadable section link."))
            if not note:
                expected += 1
            continue
        path, slug, name = link.groups()
        title = clean(name)
        match = re.match(r"(\d+\.\d+)\.? ", title)
        if match and match[1] == f"{number}.{expected}":
            section = match[1]
            expected += 1
            if not slug.startswith(section.replace(".", "-") + "-"):
                skipped.append(dict(source="contents", section=section, title=title, reason="Link differs from heading."))
                continue
        elif title.startswith("Notes ") and slug.startswith("notes-"):
            section = None
        else:
            raise ValueError("Unrecognised or nonsequential section number.")
        rows.append(dict(section=section, title=title, url=SITE + path))
    if not any(r["section"] for r in rows) or len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Missing or repeated chapter links.")
    return rows


def chapter_table(page, rows, skipped):
    """Match the optional More details table by guide section, never by row position."""
    if "<table" not in page:
        return
    table = one(r"<table\b[^>]*>(.*?)</table>", page)
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if not blocks or len(blocks) != table.count("<tr") or len(blocks) != table.count("</tr>"):
        raise ValueError("Incomplete chapter table.")
    labels = [clean(cell) for cell in re.findall(r"<th\b[^>]*>(.*?)</th>", blocks[0], re.S)]
    if labels == ["Description*", "Exemption", "Is an authorised professional legally required?",
                  "Who can provide professional advice?"]:
        fields = ["description", "exemption", "professional_required", "advice_provider"]
    elif labels == ["Description", "Exemption", "Professional"]:
        fields = ["description", "exemption", "professional"]
    else:
        raise ValueError("Unknown chapter table headings.")
    sections = {r["section"]: r for r in rows if r["section"]}
    seen = set()
    for position, block in enumerate(blocks[1:], 1):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)
        cells = [" ".join(html.unescape(re.sub(r"</?p>", " ", c)).split()) for c in cells]
        key = cells[0] if cells else None
        if key in seen:
            sections[key].pop("chapter_table", None)
            skipped.append(dict(source="chapter_table", position=position, section=key, title=sections[key]["title"],
                                reason="Repeated section. Table data withheld."))
            continue
        if key not in sections:
            if any(s.get("section") == key and s["source"] == "contents" for s in skipped):
                continue
            skipped.append(dict(source="chapter_table", position=position, section=key, reason="Unknown section."))
            continue
        seen.add(key)
        if (len(cells) != len(fields) + 1 or len(cells) != block.count("<td")
                or not all(cells) or any("<" in c for c in cells) or not re.fullmatch(r"\d+[A-Za-z]?", cells[2])):
            skipped.append(dict(source="chapter_table", position=position, section=key, title=sections[key]["title"],
                                reason="Unreadable chapter table row."))
            continue
        sections[key]["chapter_table"] = dict(zip(fields, cells[1:]))
    for key in sorted(sections.keys() - seen):
        skipped.append(dict(source="chapter_table", section=key, title=sections[key]["title"],
                            reason="Missing chapter table row."))


def table_to_paragraphs(match):
    tbl = match.group(1)
    if any(len(re.findall(rf"<{t}\b", tbl)) != tbl.count(f"</{t}>") for t in ("tr", "th", "td")):
        raise ValueError("Incomplete guidance table.")
    row_pat = r"<tr(?:\s[^>]*)?>(.*?)</tr>"
    out = []
    for row_html in re.findall(row_pat, tbl, re.S):
        cell_pat = r"<t[hd](?:\s[^>]*)?>(.*?)</t[hd]>"
        cells = []
        for cell_html in re.findall(cell_pat, row_html, re.S):
            inner = re.sub(r"</?p(?:\s[^>]*)?>", " ", cell_html)
            if "<" in inner:
                raise ValueError("Unsupported table cell formatting.")
            text = " ".join(html.unescape(inner).split())
            if text:
                cells.append(text)
        if re.sub(cell_pat, "", row_html, flags=re.S).strip():
            raise ValueError("Unsupported table row formatting.")
        if cells:
            out.append(f"<p>{html.escape(' | '.join(cells))}</p>")
    leftover = re.sub(row_pat, "", tbl, flags=re.S)
    leftover = re.sub(r"</?(?:thead|tbody|tfoot|colgroup|col)(?:\s[^>]*)?>", "", leftover, flags=re.I)
    if leftover.strip():
        raise ValueError("Unsupported table structure.")
    return "".join(out)


def paragraphs(body):
    body = re.sub(r"<br\s*/?>", " ", body)
    body = re.sub(r"</?(?:strong|em|b|i|a|sup|sub|span)(?:\s[^>]*)?>", "", body)
    if body.count("<div") != body.count("</div>") or body.count("<table") != body.count("</table>"):
        raise ValueError("Unsupported or incomplete guidance formatting. Open the source page.")
    body = re.sub(r'<div\s+class="building-highlight-note[^"]*"[^>]*>(.*?)</div>', r"\1", body, flags=re.S)
    body = re.sub(r"<table(?:\s[^>]*)?>(.*?)</table>", table_to_paragraphs, body, flags=re.S)
    pattern = r"<(p|li|h3|h4)(?:\s[^>]*)?>([^<]*)</\1>"
    values = [text for _, raw in re.findall(pattern, body)
              if (text := " ".join(html.unescape(raw).split()))]
    rest = re.sub(pattern, "", body)
    if (not values or rest.count("<ol") != rest.count("</ol>") or rest.count("<ul") != rest.count("</ul>")
            or re.sub(r"</?[ou]l(?:\s[^>]*)?>", "", rest).strip()):
        raise ValueError("Unsupported or incomplete guidance formatting. Open the source page.")
    return values


def exemption_reference(law, section):
    # 11.3 goes directly from the law heading to the named exemption.
    if law[0] == "Schedule 1 of the Building Act 2004":
        law = law[1:]
    elif section != "11.3" or not law[0].startswith("Exemption 23A. Flexible water storage bladders"):
        raise ValueError("Unverified Schedule 1 reference.")
    reference = re.match(r"Exemption\s*(\d+[A-Za-z]?)\b", law[0]) if len(law) >= 2 else None
    if not reference:
        raise ValueError("Unverified exemption wording.")
    return reference[1]


def guidance(page, section):
    heading = clean(one(r"<h1>([^<]+)</h1>", page))
    if not re.match(re.escape(section) + r"\.? ", heading):
        raise ValueError("Unexpected guidance section.")
    intro = one(r'<div class="richtext intro-text">(.*?)</div>', page)
    body = one(r'<!-- END teriary nav -->(.*?)</section>\s*<!-- END content wrapper -->', page)
    body = re.sub(r'<p><span style="[^"]+">What the law says</span></p>', '<h2>What the law says</h2>', body)
    body = body.replace("<h3>What needs consent</h3>", "<h2>What needs consent</h2>")
    chunks = re.split(r"<h2>([^<]+)</h2>", body)
    short = ["What the law says", "What is exempt", "What needs consent"]
    if section == "5.2" and chunks[1::2] == short:
        # MBIE puts a separate, unheaded blue callout after the exemption.
        # Never present the tenancy note as part of the quoted law.
        law, marker, note = chunks[2].partition('<div class="building-highlight-note-blue">')
        if not marker or not note.rstrip().endswith("</div>"):
            raise ValueError("Missing ground moisture barrier note.")
        note = note.rstrip()[:-6]
        lead, opening, rest = note.partition("<ul>")
        if not opening or not lead.strip():
            raise ValueError("Unrecognised ground moisture barrier note.")
        chunks[2:3] = [law, "Highlighted note", "<p>" + lead + "</p>" + opening + rest]
    elif section in {"2.5", "2.8", "4.2", "4.4", "6.2"} and chunks[1::2] == short:
        law, marker, note = chunks[2].partition('<p class="building-highlight-note-blue">')
        if not law.strip().endswith("</p>") or len(paragraphs(law)) != 3:
            raise ValueError("Unclear boundary after exemption wording.")
        if marker:
            chunks[2:3] = [law, "Highlighted note", marker + note]
    elif chunks[1::2] != ["What the law says", "How it works", "What is exempt", "What needs consent"]:
        raise ValueError("Missing or changed guidance headings. Open the source page.")
    rows = [dict(heading=heading, paragraphs=paragraphs(intro + chunks[0]))]
    for title, text in zip(chunks[1::2], chunks[2::2]):
        row = dict(heading=title)
        if title == "How it works":
            diagram = r'<p><img [^>]*?src="(/assets/Uploads/projects-and-consents/schedule-1/[\w-]+\.png)"[^>]*>\s*</p>'
            links = re.findall(diagram, text)
            if links:
                row["diagram_urls"] = [SITE + path for path in links]
                text = re.sub(diagram, "", text)
        row["paragraphs"] = paragraphs(text)
        rows.append(row)
    exemption_reference(rows[1]["paragraphs"], section)
    return rows


def lookup(number):
    page = fetch(INDEX)
    skipped = []
    rows = chapters(page, skipped)
    stamp = date(one(r'<p class="posted">Last updated: ([^<]+)</p>', page))
    meta = provenance(INDEX, OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(date_basis="Guide index last updated")
    if number:
        chapter = next((r for r in rows if r["chapter"] == number.split(".")[0]), None)
        if not chapter:
            raise ValueError("Requested chapter link could not be verified.")
        page = fetch(chapter["url"])
        rows = contents(page, chapter, skipped)
        # The optional overview is independent of the verified navigation and detail page.
        try:
            chapter_table(page, rows, skipped)
        except ValueError as exc:
            for row in rows:
                row.pop("chapter_table", None)
            skipped.append(dict(source="chapter_table", chapter=chapter["chapter"],
                                title=chapter["title"], reason=f"Overview withheld. {exc}"))
        stamp = date(one(r"<li>Updated on ([^<]+)</li>", page))
        meta = provenance(chapter["url"], OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(date_basis="Chapter update, individual section date unknown", chapter_url=chapter["url"])
        if any("chapter_table" in row for row in rows):
            meta["table_note"] = ("Chapter table references can differ from the section text. "
                                  "See the full section for conditions.")
        if "." in number:
            selected = [r for r in rows if r["section"] == number]
            if not selected:
                if any(s.get("section") == number for s in skipped):
                    raise ValueError("Requested section link could not be verified.")
                raise Invalid("Section missing from this chapter. Use the guide number.")
            notes = [r for r in rows if r["section"] is None]
            url = selected[0]["url"]
            rows = guidance(fetch(url), number)
            meta.update(source_url=url, retrieved_at=provenance(url, OWNER)["retrieved_at"], chapter_notes=notes)
            reference = exemption_reference(rows[1]["paragraphs"], number)
            meta.update(section_exemption=reference, chapter_table=selected[0].get("chapter_table"))
            if meta["chapter_table"] and meta["chapter_table"]["exemption"].casefold() != reference.casefold():
                meta["table_note"] = (f"MBIE references disagree. Chapter table gives {meta['chapter_table']['exemption']}, "
                                      f"section wording gives {reference}.")
    meta.update(returned=len(rows), total=len(rows), paging_complete=True, note=NOTE,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    return result_envelope(rows, meta)


def run(argv):
    meta = provenance(INDEX, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("number", nargs="?", help="Chapter or section, e.g. 7 or 7.1")
        parser.add_argument("--json", action="store_true")
        number = parser.parse_args(argv).number
        if number is not None:
            match = re.fullmatch(r"(?:(?:guide )?section (\d+\.\d+)|chapter (\d+))", plain(number))
            if match:
                number = match[1] or match[2]
            else:
                number = number.strip().strip("‘’“”\"'").strip()
        if number is not None and not re.fullmatch(r"(?:[1-9]|1[0-5])(?:\.[1-9][0-9]?)?", number):
            raise Invalid("Use chapter 1 to 15 or a guide section such as 7.1.")
        return lookup(number)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify MBIE guidance: {exc}", meta)


def print_table(table):
    print("Chapter table |", table["description"], "| Exemption", table["exemption"])
    if "professional" in table:
        print("Professional |", table["professional"])
    else:
        print("Is an authorised professional legally required?", table["professional_required"])
        print("Who can provide professional advice?", table["advice_provider"])


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print("{total} entries | {date_basis} | {latest_data} NZ".format(**meta))
        print(NOTE)
        if meta["skipped"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"])
        if "table_note" in meta:
            print(meta["table_note"])
        if meta.get("chapter_table"):
            print("Chapter source", meta["chapter_url"])
            print_table(meta["chapter_table"])
        for row in meta.get("chapter_notes", []) + out["results"]:
            if "paragraphs" in row:
                print(row["heading"])
                print(*row["paragraphs"], sep="\n")
                for diagram in row.get("diagram_urls", []):
                    print("Diagram", diagram)
            else:
                print(row.get("chapter", ""), row["title"], row["url"])
                if "chapter_table" in row:
                    print_table(row["chapter_table"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
