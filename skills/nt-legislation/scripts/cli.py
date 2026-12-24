#!/usr/bin/env python3
"""Find Northern Territory Acts by title on one NT legislation register tab."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://legislation.nt.gov.au"
INDEX = ROOT + "/en/LegislationPortal/Acts/By-Title"
OWNER = "Northern Territory Office of the Parliamentary Counsel"
TERMS = "Northern Territory copyright. See " + ROOT + "/en/Footer/Terms-of-Use"
LABELS = {"inforce": "In Force", "repealed": "Repealed"}
NOTE = ("Unofficial lookup of undated register labels. Currency and commencement unknown. "
        "Check the original register. No legal advice.")
REPEALED_NOTE = (" Repealed links are unresolved in the index. Use its alphabet tabs. "
                 "Repeated titles are separate entries.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={"legislation.nt.gov.au"}, timeout=16, max_bytes=1500000, same_page=True)


def parse(page, tab):
    active = re.findall(r'<li role="presentation" class="active">\s*<a href="'
                        r'/en/LegislationPortal/Acts/By-Title\?status=(\w+)">([^<]+)</a>', page)
    if (active != [(tab, LABELS[tab])] or "</html>" not in page or empty_page.next_page(page)
            or page.count('class="legislation-category-panel panel panel-default"') != 1):
        raise ValueError("Missing or unexpected Acts tab or paging")
    body = page.split('class="legislation-category-panel panel panel-default"')[1].split("<footer")[0]
    letters = re.findall(r'href="#header_act_acc_([A-Z])"', page)
    if not letters or letters != re.findall(r'id="header_act_acc_([A-Z])"', body):
        raise ValueError("Incomplete alphabet panels")
    links = re.findall(r"""<a href="([^"]+)" onclick="replaceHistory\('header_act_acc_([A-Z])'\)">(.*?)</a>""",
                       body, re.S)
    if (not links or len(links) != body.count("<p>") or len(links) != body.count("</p>")
            or len(links) != body.count("href=") or {letter for _, letter, _ in links} != set(letters)
            or len({path for path, _, _ in links}) != len(links)):
        raise ValueError("Incomplete or repeated Acts links")
    rows = []
    for path, letter, text in links:
        title = clean(text)
        if not title.startswith(letter):
            raise ValueError("Missing or misplaced title")
        if tab == "inforce":
            if not re.fullmatch(r"/en/Legislation/[A-Z0-9-]+", path):
                raise ValueError("Unexpected Act link")
            url = ROOT + path
        else:
            if not path.startswith("~/link.aspx?"):
                raise ValueError("Repealed links changed. Check the index")
            url = None
        rows.append(dict(title=title, register_label=LABELS[tab], letter=letter, record_url=url))
    return rows


def details(page, row):
    body, = re.findall(r'<legend[^>]*>Details</legend>(.*?)</fieldset>', page, re.S)
    title, = re.findall(r'<h3>(.*?)</h3>', body, re.S)
    fields = re.findall(r'<label>([^<]+):</label>\s*<span>(.*?)</span>', body, re.S)
    data = {k: clean(v) or None for k, v in fields}
    if (clean(title) != row["title"] or data.get("Status") != row["register_label"]
            or len(data) != len(fields) or "</html>" not in page):
        raise ValueError("Detail record does not agree with the index")
    box, = re.findall(r'<legend[^>]*>Download</legend>(.*?)</fieldset>', page, re.S)
    pdf, = re.findall(r'<a href="(https://legislation\.nt\.gov\.au/api/sitecore/Act/PDF\?id=\d+)">', box)
    row.update(pdf_url=pdf, reprint=data["Reprint"], agency=data["Agency"], remarks=data["Remarks"])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("title")
    parser.add_argument("--register", choices=LABELS, default="inforce")
    parser.add_argument("--exact", action="store_true", help="full title, including year where listed")
    parser.add_argument("--json", action="store_true")
    source = INDEX
    try:
        args = parser.parse_args(argv)
        term = plain(args.title)
        if not term:
            raise InputError("Supply part of an Act title")
        if args.register == "repealed":
            source += "?status=repealed"
        rows = parse(fetch(source), args.register)
        found = [r for r in rows if term in plain(r["title"])
                 and (not args.exact or term == plain(r["title"]))]
        if not found:
            raise InputError(f"No matching title on the {LABELS[args.register]} tab")
        if args.exact and args.register == "inforce":
            if len(found) != 1:
                raise ValueError("Ambiguous in-force record")
            details(fetch(found[0]["record_url"]), found[0])
        meta = provenance(source, OWNER, licence=TERMS)
        meta.update(register=LABELS[args.register], latest_data=None, total_entries=len(rows),
                    matched=len(found), paging_complete=True,
                    note=NOTE + (REPEALED_NOTE if args.register == "repealed" else ""))
        return result_envelope(found, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(source, OWNER, licence=TERMS), retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        return error_envelope(code, str(exc) if code == 2 else f"Check NT register: {exc}",
                              provenance(source, OWNER, licence=TERMS))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} · {meta['source_url']} · retrieved {meta['retrieved_at']}")
        print(f"{meta['matched']} of {meta['total_entries']} entries · {meta['register']}")
        print(meta["note"])
        for row in data["results"]:
            print(row["title"], row["record_url"] or f"· see letter {row['letter']} on the index")
            if "pdf_url" in row:
                print(f"Reprint {row['reprint'] or 'unknown'} · {row['agency'] or 'agency unknown'}")
                if row["remarks"]:
                    print(row["remarks"])
                print(row["pdf_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
