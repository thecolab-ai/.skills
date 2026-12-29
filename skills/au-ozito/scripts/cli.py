#!/usr/bin/env python3
"""Find Australian Ozito model codes and read the technical details on one product page."""
import argparse
import html
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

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


def model_code(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[\u2010-\u2015\u2212]", "-", text.strip())
    return re.sub(r"\s*-\s*|\s+", "-", text.upper())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


INDEX = ROOT + "sitemap.xml"


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.ozito.com.au"}, timeout=14, max_bytes=1_000_000)
    requested, received = urlsplit(url), urlsplit(final)
    expected_query = sorted(parse_qsl(requested.query, keep_blank_values=True))
    if (received.scheme != requested.scheme or received.netloc != requested.netloc
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(received.query, keep_blank_values=True)) != expected_query):
        raise ValueError("Redirect changed the source path or query")
    return raw.decode("utf-8", "replace")


def records(xml, kind, child):
    require("<!" not in xml and "\ufffd" not in xml, "Unexpected XML declaration or encoding")
    root = ET.fromstring(xml)
    require(root.tag.endswith("/sitemap/0.9}" + kind) and len(root), "Unexpected sitemap")
    for node in root:
        require(node.tag.endswith("}" + child), "Malformed index entry")
        locations = node.findall("{*}loc")
        url = locations[0].text if len(locations) == 1 else None
        require(url or child == "url", "Missing sitemap location")
        yield url or "", node


def index_url(xml):
    # Follow the public product sitemap link in the index. Its routing query can change.
    links = [url for url, _ in records(xml, "sitemapindex", "sitemap") if "itemrepoitems" in url]
    require(len(links) == 1 and links[0].startswith(INDEX + "?tx_seo%5Bsitemap%5D=itemrepoitems"),
            "Missing or split product sitemap")
    return links[0]


def catalog(xml, skipped=None):
    if skipped is None:
        skipped = []
    result = {}
    seen = set()
    for number, (url, node) in enumerate(records(xml, "urlset", "url"), 1):
        part = re.fullmatch(re.escape(ROOT) + r"p/([0-9]{7,8})-([a-z0-9-]+)/", url)
        if not part:
            skipped.append(f"Sitemap row {number}")
            continue
        code = part[2].upper()
        require(code not in seen, "Duplicate model path")
        seen.add(code)
        try:
            modified, = node.findall("{*}lastmod")
            stamp = datetime.fromisoformat(modified.text or "")
            require(stamp.tzinfo and stamp <= datetime.now(timezone.utc), "Invalid sitemap date")
        except ValueError:
            skipped.append(code)
            continue
        result[code] = dict(model=code, article=part[1], url=url, sitemap_modified=modified.text)
    require(len(result) >= MIN_MODELS, "Short or unverified product index")
    return result


MIN_MODELS = 300


def parse(page, item, skipped=None):
    page = visible_html(page)
    if skipped is None:
        skipped = []
    require("</html>" in page and "\ufffd" not in page and
            one(r'<meta name="canonical" content="([^"]+)"', page) == item["url"], "Incomplete or wrong product")
    page = re.sub(r"<script\b.*?</script>|<!--.*?-->", "", page, flags=re.S)
    name = plain(one(r"<h1\b[^>]*>(.*?)</h1>", page))
    models = re.findall(r'class="information__bunnings"><span[^>]*><span>([^<]+)', page)
    require(name and set(models) == {item["model"]} and
            set(re.findall(r'data-bv-product-id="([^"]+)"', page)) == {item["article"] + "-oz"},
            "Model or article mismatch")
    table = one(r'id="technical-details"(.*?)<div class="section-row', page)
    header, *blocks = re.split(r'<div class="[^"]* tr tr-(?:odd|even)(?:\s+[^"]*)?"[^>]*>', table)
    require("Technical details</h2>" in header and blocks and 'class="td"' not in header
            and len(blocks) == table.count(" tr tr-"), "Malformed or missing specification rows")
    rows = []
    for number, block in enumerate(blocks, 1):
        labels = re.findall(r'<div class="td"><span class="bold">([^<]*)</span></div>', block)
        values = re.findall(r'<div class="td"><span>([^<]*)</span></div>', block)
        label = plain(labels[0]) if len(labels) == 1 else ""
        value = plain(values[0]) if len(values) == 1 else ""
        if not label or not value or block.count('class="td"') != 2:
            skipped.append(f"Specification {number}" + (f" ({label})" if label else ""))
            continue
        rows.append(dict(label=label, value=value))
    require(rows, "No verifiable technical details")
    warranties = []
    for features in re.findall(r'class="information__content -standard-list">\s*<ul>(.*?)</ul>', page, re.S):
        for bullet in re.findall(r"<li\b[^>]*>(.*?)</li>", features, re.S):
            line = plain(bullet)
            if line.startswith("Warranty Information:"):
                warranties.append(line)
    labels = link = None
    if 'id="downloads"' in page or "Related downloads</h2>" in page:
        section = one(r'id="downloads".*?Related downloads</h2>(.*?)<div class="section-row', page)
        downloads = section.split("download__download")[1:]
        require(downloads, "Unverified download section")
        labels = []
        for number, block in enumerate(downloads, 1):
            anchors = re.findall(r'<a href="[^"]+"[^>]*>(.*?)</a>', block, re.S)
            if len(anchors) == 1 and plain(anchors[0]):
                labels.append(plain(anchors[0]))
            else:
                skipped.append(f"Download {number}")
        if labels:
            link = item["url"] + "#downloads"
        else:
            labels = None
    warnings = []
    lengths = re.findall(r"\b(\d+(?:\.\d+)?)\s*mm\b", name, re.I)
    for row in rows:
        if row["label"] == "Length" and len(lengths) == 1:
            mm = re.fullmatch(r"(\d+(?:\.\d+)?)\s*mm", row["value"], re.I)
            if mm and mm[1] != lengths[0]:
                warnings.append("Title measurement differs from listed Length. Actual size unknown.")
        if "Â" in row["value"] or "Ã" in row["value"]:
            warnings.append("Possible source encoding issue in " + row["label"])
    dimensions = {r["label"]: float(r["value"].split()[0]) for r in rows
                  if re.fullmatch(r"[0-9]+(?:\.[0-9]+)? mm", r["value"])}
    if dimensions.get("Max. cutting depth", 0) > dimensions.get("Max. disc diameter", float("inf")):
        warnings.append("Listed cutting depth exceeds disc diameter. Actual cutting depth unknown.")
    return rows, dict(**item, name=name, warnings=warnings, warranty_labels=warranties or None,
                      download_labels=labels, downloads_url=link, total=len(rows),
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
        model = model_code(args.model)
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{1,39}", model):
            raise InputError("Supply the printed model code (at least two characters)")
        url = index_url(fetch(url))
        skipped = []
        entries = catalog(fetch(url), skipped)
        if args.list:
            rows = [e for e in entries.values() if e["model"].startswith(model)]
            if not rows and skipped:
                raise ValueError(f"Matches unknown. Skipped {len(skipped)} entries: {', '.join(skipped)}")
            if not rows:
                raise InputError("No matching model prefix in index")
            info = dict(prefix=model, indexed=len(entries), total=len(rows), paging_complete=True,
                        latest_data=None, note=NOTE)
        else:
            if model not in entries and skipped:
                raise ValueError(f"Model presence unknown. Skipped {len(skipped)} entries: {', '.join(skipped)}")
            if model not in entries:
                raise InputError("Unknown model code. Try a prefix with --list")
            item = entries[model]
            url = item["url"]
            rows, info = parse(fetch(url), item, skipped)
        info.update(skipped=skipped, skipped_count=len(skipped))
        if skipped:
            info["note"] += f" Skipped {len(skipped)} entries: {', '.join(skipped)}."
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
        print(f"{url} • {meta['retrieved_at']} • {meta['note']}")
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
            for warranty in meta["warranty_labels"] or []:
                print(warranty)
            print(meta["downloads_url"] or "Downloads unknown", ", ".join(meta["download_labels"] or []))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
