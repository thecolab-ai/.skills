#!/usr/bin/env python3
"""Find Batteries Direct listings and read one product details table."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://batteriesdirect.com.au/"
NOTE = ("Undated listing. AUD inferred from Australian storefront. Stock and delivery unknown. "
        "Preserve pack labels. No suitability checks. See product page for warnings and restrictions.")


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


SPECS = {"Selling Unit", "Chemistry", "Voltage", "Nominal Capacity", "Brand", "Size",
         "Width", "Height", "Length/Breadth/Depth", "Weight", "Weight(kg)", "Diameter",
         "Length(mm)", "Width(mm)", "Height(mm)", "Voltage(V)", "Capacity(Ah)"}


def price(text):
    require(re.fullmatch(r"\$[1-9]\d*(?:\.\d{1,2})?", text), "Unexpected listed price")
    return text[1:]


def search(page, url):
    term = plain(one(r"<h1>Search Results</h1>\s*<p>\s*Search results for <i>(.*?)</i>", page))
    require(term == url.split("/")[-1] and "Didn't find" in page and
            not re.search(r'page=|class="pagination|rel="next"', page), "Changed or paginated search")
    cards = page.split('class="single_trend"')[1:]
    if not cards:
        body = page.split("<h1>Search Results</h1>", 1)[1].partition("Didn't find")[0]
        if ('class="mixitup_items clearfix"' in body and not re.search(
                r'single_trend|QUICK ADD|/shop/product/|product_id|\ufffd', body)
                and re.search(r'<div class="row">\s*</div>\s*<div class="row">', body)
                and "Didn't find what your looking for?" in page):
            raise InputError("No matching product cards. The site may list categories only.")
        raise ValueError("Unrecognised search layout")
    require(len(cards) >= page.count("QUICK ADD") and len(cards) >= page.count('class="single_trend_label '),
            "Unmatched product cards")
    rows, skipped = [], []
    for index, block in enumerate(cards, 1):
        try:
            card = one(r'class="single_trend_label text-center"(.*?)QUICK ADD', block)
            require("\ufffd" not in card, "Unreadable card")
            path, pid, model = one(r'<a href="(/shop/product/([1-9]\d{0,7})/[^"<>]*\.html)">'
                                   r'<h3[^>]*><b>(.*?)</b></h3>', card)
            previews = re.findall(r'<div style="height:100px;">(.*?)</div>', card, re.S)
            require(len(previews) <= 1, "Ambiguous preview")
            label = plain(previews[0]) if previews else None
            amount = plain(one(r'<h4[^>]*>(.*?)</h4>', card))
            require(plain(model), "Blank model")
            rows.append(dict(product_id=pid, model=plain(model), preview=label, price_aud=price(amount),
                             url=ROOT.rstrip("/") + html.unescape(path)))
        except ValueError:
            match = re.search(r'/shop/product/([1-9]\d*)/', block)
            skipped.append(match[1] if match else f"Card {index}")
    require(rows, "No verifiable product cards")
    require(len({r["product_id"] for r in rows}) == len(rows), "Repeated result")
    return rows, dict(query=term, returned=len(rows), total=None, paging_complete=None,
                      skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                      scope="Search cards only. Broad matches and shortened titles. Full count and GST unknown.")


def detail(page, url):
    if (re.search(r"<h1>\s*</h1>", page) and "No Price has been entered for this item." in page
            and 'name="product_id"' not in page and
            re.search(r"<b>Model No</b></td>\s*<td[^>]*>\s*<b></b>\s*</td>", page)):
        raise InputError("Product not found")
    pid = one(r'name="product_id" value="(\d+)"', page)
    require(pid == url.split("/")[-2], "Wrong product ID")
    amount = plain(one(r'<h3>\s*<span[^>]*>([^<]+)</span><span[^>]*>inc GST\.</span></h3>', page))
    tables = re.findall(r'<table width="100%" border="0" cellspacing="1" cellpadding="10">(.*?)</table>',
                        page, re.S)
    table, = [t for t in tables if "<b>Model No</b>" in t]
    cells = [plain(x) for x in re.findall(r"<td [^>]+>(.*?)</td>", table, re.S)]
    require(len(cells) >= 4 and len(cells) % 2 == 0 and len(cells) == table.count("<td") ==
            table.count("</td>"), "Incomplete product details")
    fields = {}
    for key, value in zip(cells[::2], cells[1::2]):
        require(key and value, "Empty field")
        if key in SPECS or key in ("Model No", "Description"):
            require(key not in fields or fields[key].casefold() == value.casefold(), "Conflicting values")
            fields[key] = value
    name = fields.pop("Description", None)
    model = fields.pop("Model No")
    visible_model = plain(one(r'<p class="detail">([^<]+)<br>', page))
    require(visible_model == model, "Product model mismatch")
    if name:
        headings = re.findall(r"<h1>(.*?)</h1>", page, re.S)
        require(headings and plain(headings[0]).endswith(name), "Product heading mismatch")
    row = dict(product_id=pid, model=model, title=name, price_aud=price(amount), includes_gst=True,
               selling_unit=fields.pop("Selling Unit", None), specifications=fields, url=url)
    return [row], dict(returned=1, total=1, paging_complete=True,
                       scope="One product. Price includes GST. Missing title, selling unit or specifications unknown.")


def parse(page, url):
    require("</html>" in page and ("/search/" in url or "\ufffd" not in page), "Malformed or truncated page")
    page = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.S)
    rows, info = search(page, url) if "/search/" in url else detail(page, url)
    return rows, dict(info, latest_data=None, note=NOTE)


def fetch_page(url):
    body, content_type, _ = nzfetch.fetch_bytes(
        url, allowed_hosts={"batteriesdirect.com.au"}, timeout=14, max_bytes=4_000_000, expect_json=False)
    # Preserve valid UTF-8 even on pages with some legacy single-byte text.
    if re.search(r'(?i);\s*charset\s*=\s*"?iso-8859-1"?(?:\s*;|\s*$)', content_type):
        page = body.decode("utf-8", "surrogateescape")
        # Only printable Latin-1 bytes can replace failed UTF-8 sequences.
        return re.sub(r"[\udc80-\udcff]", lambda m: chr(ord(m[0]) - 0xdc00) if m[0] >= "\udca0" else "\ufffd", page)
    return body.decode("utf-8", "replace")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["search", "product"])
    parser.add_argument("query", help="Single search term or numeric product ID")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Batteries Direct", licence="No open data licence identified.")

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{1,39}", args.query):
                raise InputError("Supply one search term using letters, digits and hyphens")
            url += "shop/search/keyword/" + args.query.lower()
        else:
            if not re.fullmatch("[1-9][0-9]{0,7}", args.query):
                raise InputError("Supply a numeric product ID from search")
            url += "shop/product/" + args.query + "/.html"
        page = fetch_page(url)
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
            code, message = 2, "Batteries Direct page not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Batteries Direct page: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        print(len(rows), "returned.", meta["scope"])
        if meta.get("skipped"):
            print("Partial results. Skipped", meta["skipped_count"], "cards:", ", ".join(meta["skipped"]))
        for row in rows:
            print(row["product_id"], row["model"], "$" + row["price_aud"],
                  row.get("preview") or row.get("title", "preview unavailable") or "title unknown")
            if "preview" in row:
                print(row["url"])
            else:
                print("Selling unit", row["selling_unit"] or "unknown")
                for key, value in row["specifications"].items():
                    print(key, value)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
