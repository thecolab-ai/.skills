#!/usr/bin/env python3
"""Find Smeg Australia appliance manuals and labelled specifications by exact model number, including product and packaged dimensions. Excludes stock, prices and installation advice."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

from urllib.parse import urlsplit

ROOT = "https://www.smeg.com/au/products/"
NOTE = ("Undated Australian listing. Values and units as shown. Missing fields or documents unknown. "
        "Document links have not been opened. No availability information.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def documents(page):
    links = []
    for path, label in re.findall(r'<a href="(https://doc\.smeg\.it/[^"]+)"[^>]*>(.*?)</a>', page, re.S):
        target = urlsplit(path)
        require(target.netloc == "doc.smeg.it" and not target.query and not target.fragment
                and re.fullmatch(r"/qr/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+", target.path)
                and plain(label), "Changed document link")
        links.append(dict(label=plain(label), url=path))
    references = re.findall(r'href=["\x27](?:https?:)?//doc\.smeg\.it/', page, re.I)
    require(len(references) == len(links), "Incomplete document list")
    return links or None


def parse(page, url):
    require(page.strip().endswith("</html>") and "\ufffd" not in page, "Incomplete HTML")
    empty_page.no_next_page(page)
    model = one(r'<span\b[^>]*\sclass="code"[^>]*>([^<]+)</span>', page)
    name = plain(one(r"<h1\b[^>]*>(.*?)</h1>", page))
    require(name and ROOT + model == url and one(r'<link rel="canonical" href="([^"]+)"', page) == url,
            "Requested model not confirmed")
    sections = re.split(r'<button [^>]*class="product-detail__trigger"[^>]*>', page)[1:]
    require(sections and len(sections) == page.count('class="product-detail__trigger"'),
            "Missing specification sections")
    rows = []
    for section in sections:
        heading, sep, body = section.partition("</button>")
        title = plain(heading)
        require(sep and title, "Missing section title")
        fields = body.split('<div class="detail"')[1:]
        for field in fields:
            label = plain(one(r'<span class="detail__label">(.*?)</span>', field))
            # Some values are followed by a help icon inside the same span.
            value = one(r'<span class="detail__txt">(.*?)</span>', field)
            value = plain(value.split('<span data-toggle="popover"')[0])
            require(label and value, "Missing label or value")
            rows.append(dict(section=title, label=label, value=value))
    require(rows and len(rows) == page.count('class="detail__label"') == page.count('class="detail__txt"')
            == page.count('class="detail"'), "Missing or incomplete specification list")
    links = documents(page)
    return rows, dict(latest_data=None, name=name, model=model, total=len(rows), documents=links,
                      document_count=len(links or []), paginated=False, note=NOTE)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("model", help="Exact Smeg model number, including any suffix")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Smeg Australia", licence="No open data licence identified.")

    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{1,39}", args.model):
            raise InputError("Supply the full model number")
        url += args.model.upper()
        page = nzfetch.fetch_text(url, allowed_hosts={"www.smeg.com"}, timeout=14, max_bytes=2_000_000, same_page=True)
        rows, info = parse(page, url)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Smeg model not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Smeg model: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        print(f"{meta['model']} | {meta['name']} | {meta['total']} specifications")
        print(f"{meta['document_count']} document links listed")
        for link in meta["documents"] or []:
            print(link["label"], link["url"])
        for row in rows:
            print(row["section"], "|", row["label"], row["value"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
