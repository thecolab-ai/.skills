"""Parsers for Medsafe's product search, product detail and data sheet/CMI search pages.

Only the fields named here are read. Leaflet contents, indications, doses, manufacturers
and postal addresses are left on Medsafe's pages.
"""
from __future__ import annotations

import html
import re
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlparse

SITE = "https://www.medsafe.govt.nz/"
PRODUCT_COLUMNS = ["product", "active ingredients", "sponsor", "status", "approval date", "notification date"]
LEAFLET_COLUMNS = ["type", "active ingredient(s)", "trade name", "sponsor", "status"]
LEAFLET_TYPES = {"cmi": "Consumer Medicine Information", "data sheet": "Data Sheet"}
_PREVIOUS = re.compile(r"\s*\(Previously known as:\s*(.*)\)\s*$", re.I)
_CLASSIFICATION = re.compile(r"\s*\((General sale|Pharmacy only|Restricted|Prescription|Class [ABC]\d* Controlled Drug)\)\s*$", re.I)
_FILE_SIZE = re.compile(r"\s*\(pdf,[^()]*\)\s*$", re.I)


class _Tables(HTMLParser):
    """Collect each table as rows of cells holding text, first-line text and links."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[dict[str, object]]]] = []
        self._open: list[dict[str, object]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self._open.append({"rows": [], "cell": None})
        elif self._open:
            table = self._open[-1]
            if tag == "tr":
                table["rows"].append([])
            elif tag in {"td", "th"} and table["rows"]:
                table["cell"] = {"lines": [""], "links": []}
                table["rows"][-1].append(table["cell"])
            elif table["cell"] is not None:
                if tag == "br":
                    table["cell"]["lines"].append("")
                elif tag == "a" and dict(attrs).get("href"):
                    table["cell"]["links"].append(dict(attrs)["href"])

    handle_startendtag = handle_starttag

    def handle_data(self, data: str) -> None:
        if self._open and self._open[-1]["cell"] is not None:
            self._open[-1]["cell"]["lines"][-1] += data

    def handle_endtag(self, tag: str) -> None:
        if not self._open:
            return
        if tag in {"td", "th"}:
            self._open[-1]["cell"] = None
        elif tag == "table":
            self.tables.append(self._open.pop()["rows"])


def _tables(text: str) -> list[list[list[dict[str, object]]]]:
    parser = _Tables()
    parser.feed(text)
    parser.close()
    return parser.tables


def _text(cell: dict[str, object]) -> str:
    # Some old names are escaped twice at source, for example "Cold &amp;amp; Flu".
    return html.unescape(" ".join(" ".join(cell["lines"]).split()))


def _first_line(cell: dict[str, object]) -> str | None:
    return html.unescape(" ".join(cell["lines"][0].split())) or None


def _date(value: str) -> str | None:
    """Convert Medsafe's day/month/year to ISO 8601."""
    return datetime.strptime(value, "%d/%m/%Y").date().isoformat() if value else None


def _split_previous(value: str) -> tuple[str, list[str]]:
    match = _PREVIOUS.search(value)
    if not match:
        return value, []
    return value[: match.start()], [name.strip() for name in match.group(1).split(", ") if name.strip()]


def _grid(text: str, columns: list[str], what: str) -> tuple[int, list[list[dict[str, object]]]]:
    """Return the total the page states and the non-blank rows of its results table."""
    stated = re.search(r"<strong[^>]*>\s*([\d,]+) records? found\s*</strong>", text, re.I)
    table = next((rows for rows in _tables(text) if rows and [_text(cell).casefold() for cell in rows[0]] == columns), None)
    if not stated or table is None:
        raise ValueError(f"Medsafe {what} did not contain the expected results table")
    rows = [row for row in table[1:] if any(_text(cell) for cell in row)]
    if any(len(row) != len(columns) for row in rows):
        raise ValueError(f"Medsafe {what} contained a row with unexpected columns")
    return int(stated.group(1).replace(",", "")), rows


def _pdf_url(link: object) -> str | None:
    url = urljoin(SITE, str(link))
    parsed = urlparse(url)
    ok = parsed.scheme == "https" and parsed.netloc == "www.medsafe.govt.nz" and parsed.path.casefold().endswith(".pdf")
    return url if ok else None


def parse_products(text: str) -> list[dict[str, object]]:
    total, rows = _grid(text, PRODUCT_COLUMNS, "product search")
    if total != len(rows):
        raise ValueError(f"Medsafe product search stated {total} records but listed {len(rows)}")
    products = []
    for product, ingredients, sponsor, status, approved, notified in rows:
        detail = urljoin(SITE + "DbSearch/", str((product["links"] or [""])[0]))
        ident = parse_qs(urlparse(detail).query).get("Product_id", [""])[0]
        if not ident.isdigit() or not _text(status):
            raise ValueError("Medsafe product search contained a product without an ID or status")
        name, previous = _split_previous(_text(product))
        classification = _CLASSIFICATION.search(name)
        # A comma followed by a space ends the trade name; "1:200,000" does not.
        trade_name, _, form = (name[: classification.start()] if classification else name).partition(", ")
        products.append({
            "product_id": ident,
            "trade_name": trade_name.strip(),
            "form_and_strength": form.strip() or None,
            "active_ingredients": _text(ingredients) or None,
            "sponsor": _text(sponsor) or None,
            "status": _text(status),
            "classification": classification.group(1) if classification else None,
            "approval_date": _date(_text(approved)),
            "status_notification_date": _date(_text(notified)),
            "previous_names": previous,
            "source_url": f"{SITE}DbSearch/ProductDetail?Product_id={ident}",
        })
    return products


def parse_leaflets(text: str) -> tuple[int, list[dict[str, object]]]:
    """Return the stated total and this page's rows; the site shows 20 a page."""
    total, rows = _grid(text, LEAFLET_COLUMNS, "data sheet and CMI search")
    leaflets = []
    for kind, ingredients, name_cell, sponsor, status in rows:
        code = _text(kind).casefold()
        if code not in LEAFLET_TYPES:
            raise ValueError(f"Medsafe listed an unknown document type {_text(kind)!r}")
        name, previous = _split_previous(_FILE_SIZE.sub("", _text(name_cell)))
        links = name_cell["links"]
        leaflets.append({
            "type": LEAFLET_TYPES[code],
            "name": name.strip(),
            "active_ingredients": _text(ingredients) or None,
            "sponsor": _text(sponsor) or None,
            "status": _text(status) or None,
            "previous_names": previous,
            "url": _pdf_url(links[0]) if links else None,
        })
    if len(leaflets) > total or (total and not leaflets):
        raise ValueError(f"Medsafe stated {total} documents but listed {len(leaflets)}")
    return total, leaflets


def parse_product_detail(text: str, product_id: str) -> dict[str, object] | None:
    """Read the labelled header fields and links. None means Medsafe has no such product."""
    if "Product Detail" not in text:
        raise ValueError("Medsafe product page was not recognisable")
    tables = _tables(text)
    if not tables:
        return None
    fields: dict[str, dict[str, object]] = {}
    ingredients: list[str] = []
    for rows in tables:
        # Only the first labelled table describes the product; a later one lists changes, also with an application date.
        for labels, values in zip(rows, rows[1:]) if rows and rows[0] and _text(rows[0][0]) == "Trade Name" else ():
            if len(labels) == len(values):
                fields.update({_text(label).casefold(): value for label, value in zip(labels, values) if _text(label)})
        if rows and [_text(cell).casefold() for cell in rows[0]] == ["component", "ingredient", "manufacturer"]:
            section = ""
            for row in rows[1:]:
                value = _text(row[1]) if len(row) > 1 else ""
                if value in {"Active", "Excipient"}:
                    section = value
                elif section == "Active" and value and value not in ingredients:
                    ingredients.append(value)
    required = ("trade name", "dose form", "strength", "sponsor", "application date", "regulatory status", "classification")
    if any(label not in fields for label in required) or not _text(fields["trade name"]):
        raise ValueError("Medsafe product page was missing expected fields")
    status = _first_line(fields["regulatory status"])
    if not status:
        raise ValueError("Medsafe product page did not state a regulatory status")
    approved = re.search(r"Approval date:\s*(\d{1,2}/\d{1,2}/\d{4})", _text(fields["regulatory status"]))
    file_ref = re.search(r"File ref:\s*([^<]+)", text)
    links = [_pdf_url(link) for link in re.findall(r'<a\b[^>]*href="([^"]+\.pdf)"', text, re.I)]
    return {
        "product_id": product_id,
        "trade_name": _text(fields["trade name"]),
        "dose_form": _text(fields["dose form"]) or None,
        "strength": _text(fields["strength"]) or None,
        "active_ingredients": ingredients,
        "sponsor": _first_line(fields["sponsor"]),
        "status": status,
        "classification": _text(fields["classification"]) or None,
        "application_date": _date(_text(fields["application date"])),
        "approval_date": _date(approved.group(1)) if approved else None,
        "file_reference": html.unescape(file_ref.group(1)).strip() if file_ref else None,
        "data_sheet_url": next((url for url in links if url and "/profs/datasheet/" in url.casefold()), None),
        "consumer_leaflet_url": next((url for url in links if url and "/consumers/cmi/" in url.casefold()), None),
        "source_url": f"{SITE}DbSearch/ProductDetail?Product_id={product_id}",
    }
