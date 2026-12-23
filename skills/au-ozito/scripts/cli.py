#!/usr/bin/env python3
"""Find Australian Ozito model codes and read the technical details on one product page."""
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.ozito.com.au/"
NOTE = ("Australian pages. Sitemap lastmod dates can reflect site-wide changes. Spec update dates unknown. "
        "Preserve labels and units. Do not infer fit, suitability or what else is included. "
        "Download labels only. Documents not checked.")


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


INDEX = ROOT + "sitemap.xml"


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={"www.ozito.com.au"}, timeout=14, max_bytes=1_000_000)


def records(xml, kind, child):
    require("<!" not in xml and "\ufffd" not in xml, "Unexpected XML declaration or encoding")
    root = ET.fromstring(xml)
    require(root.tag.endswith("/sitemap/0.9}" + kind) and len(root), "Unexpected sitemap")
    for node in root:
        loc, = node.findall("{*}loc")
        require(node.tag.endswith("}" + child) and loc.text, "Malformed index entry")
        yield loc.text, node


def index_url(xml):
    # Follow the public product sitemap link in the index. Its routing query can change.
    links = [url for url, _ in records(xml, "sitemapindex", "sitemap") if "itemrepoitems" in url]
    require(len(links) == 1 and links[0].startswith(INDEX + "?tx_seo%5Bsitemap%5D=itemrepoitems"),
            "Missing or split product sitemap")
    return links[0]


def catalog(xml):
    result = {}
    for url, node in records(xml, "urlset", "url"):
        part = re.fullmatch(re.escape(ROOT) + r"p/(\d{7,8})-([a-z0-9-]+)/", url)
        require(part and part[2].upper() not in result, "Invalid or duplicate model path")
        modified, = node.findall("{*}lastmod")
        stamp = datetime.fromisoformat(modified.text)
        require(stamp.tzinfo and stamp <= datetime.now(timezone.utc), "Invalid sitemap date")
        code = part[2].upper()
        result[code] = dict(model=code, article=part[1], url=url, sitemap_modified=modified.text)
    require(len(result) >= MIN_MODELS, "Short product index")
    return result


MIN_MODELS = 300


def parse(page, item):
    require("</html>" in page and "\ufffd" not in page and
            one(r'<meta name="canonical" content="([^"]+)"', page) == item["url"], "Incomplete or wrong product")
    page = re.sub(r"<script\b.*?</script>|<!--.*?-->", "", page, flags=re.S)
    name = plain(one(r"<h1\b[^>]*>(.*?)</h1>", page))
    models = re.findall(r'class="information__bunnings"><span[^>]*><span>([^<]+)', page)
    require(name and set(models) == {item["model"]} and
            set(re.findall(r'data-bv-product-id="([^"]+)"', page)) == {item["article"] + "-oz"},
            "Model or article mismatch")
    table = one(r'id="technical-details"(.*?)<div class="section-row', page)
    pairs = re.findall(r'<div class="td"><span class="bold">([^<]+)</span></div>\s*'
                       r'<div class="td"><span>([^<]+)</span></div>', table)
    require("Technical details</h2>" in table and len(pairs) == table.count(" tr tr-") and
            2 * len(pairs) == table.count('class="td"') and pairs, "Malformed or missing specification rows")
    rows = [dict(label=plain(k), value=plain(v)) for k, v in pairs]
    require(all(r["label"] and r["value"] for r in rows), "Blank technical field")
    labels = link = None
    if 'id="downloads"' in page or "Related downloads</h2>" in page:
        section = one(r'id="downloads".*?Related downloads</h2>(.*?)<div class="section-row', page)
        labels = [plain(label) for label in re.findall(r'<a href="[^"]+"[^>]*>(.*?)</a>', section, re.S)]
        require(labels and all(labels) and len(labels) == section.count("download__download"),
                "Unverified download labels")
        link = item["url"] + "#downloads"
    warnings = []
    lengths = re.findall(r"\b(\d+(?:\.\d+)?)\s*mm\b", name, re.I)
    for row in rows:
        if row["label"] == "Length" and len(lengths) == 1:
            mm = re.fullmatch(r"(\d+(?:\.\d+)?)\s*mm", row["value"], re.I)
            if mm and mm[1] != lengths[0]:
                warnings.append("Title measurement differs from listed Length. Actual size unknown.")
        if "Â" in row["value"] or "Ã" in row["value"]:
            warnings.append("Possible source encoding issue in " + row["label"])
    return rows, dict(**item, name=name, warnings=warnings, download_labels=labels, downloads_url=link, total=len(rows),
                      latest_data=None, note=NOTE, paging_complete=True)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("model", help="Exact model code, or code prefix with --list")
    parser.add_argument("--list", action="store_true", help="Search the Australian model index")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    retry = None

    def metadata():
        return provenance(url, "Einhell Australia Pty Ltd", licence="© Einhell Australia Pty Ltd. Non-commercial lookup only.")

    try:
        args = parser.parse_args(argv)
        model = args.model.upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{1,39}", model):
            raise InputError("Supply the printed model code (at least two characters)")
        url = index_url(fetch(url))
        entries = catalog(fetch(url))
        if args.list:
            rows = [e for e in entries.values() if e["model"].startswith(model)]
            if not rows:
                raise InputError("No matching model prefix in index")
            info = dict(prefix=model, indexed=len(entries), total=len(rows), paging_complete=True,
                        latest_data=None, note=NOTE)
        else:
            if model not in entries:
                raise InputError("Unknown model code. Try a prefix with --list")
            item = entries[model]
            url = item["url"]
            rows, info = parse(fetch(url), item)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            if url.startswith(INDEX):
                code, message = 5, "Ozito sitemap unavailable (HTTP 404). Model presence unknown."
            else:
                code, message = 2, "Indexed product page not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify Ozito model: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        if args.list:
            print(len(rows), "matches in", meta["indexed"], "model URLs")
            for row in rows:
                print(row["model"], row["url"], "sitemap modified", row["sitemap_modified"])
        else:
            print(meta["model"], meta["name"], "sitemap modified", meta["sitemap_modified"])
            for warning in meta["warnings"]:
                print("Warning:", warning)
            print(len(rows), "technical details")
            for row in rows:
                print(row["label"], row["value"])
            print(meta["downloads_url"] or "Downloads unknown", ", ".join(meta["download_labels"] or []))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
