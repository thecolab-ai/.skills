#!/usr/bin/env python3
"""Find repair fees in the 99 Bikes Australia workshop tables."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import unstruck_prices, visible_html

HOST = "99bikes.com.au"
URL = "https://" + HOST + "/pages/workshop"
PACKAGES = ["Kids", "Tune-Up", "Basic", "Standard", "Premium", "Ultimate"]
OPTION_COUNT = 59
ADDON_COUNT = 11
GROUP_COUNT = 11
NOTE = ("AUD including GST. Update date unknown. Club and With Service are separate columns. "
        "Package add-ons may differ from With Service. EA means each. Parts and surcharges may be extra. "
        "^ marks eligible standard installs in bike rows. E-scooter repairs limited to brands sold by 99 Bikes.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def table(page, name):
    block, = re.findall(r'<table class="' + name + r'">.*?</table>', page, re.S)
    grid = ET.fromstring(block.replace("&nbsp;", " ").replace("& ", "&amp; "))
    if grid.find(".//*[@rowspan]") is not None:
        raise ValueError("A row span can shift prices in subsequent rows")
    return grid


def label(cell):
    return " ".join(" ".join(cell.itertext()).split())


def price(cell, addon=False):
    markers = [e.get("aria-label") for e in cell.iter() if "aria-label" in e.attrib]
    value = label(cell)
    if markers:
        if value or len(markers) != 1 or markers[0] not in ("Included", "Not Included"):
            raise ValueError("Unexpected inclusion marker")
        return markers[0]
    prefix = "Club Price " if addon else ""
    if not re.fullmatch(prefix + r"(?:From )?\$[1-9][0-9]*(?:\.[0-9]{2})?(?: EA)?", value):
        raise ValueError("Unrecognised price or unit")
    return value


def verified_rows(name, entries, parse_rate, skipped):
    """Reject ambiguous prices locally after checking the table layout."""
    counts = Counter((group, service) for group, service, _ in entries)
    rows = []
    for pos, (group, service, tr) in enumerate(entries, 1):
        try:
            if not service or counts[group, service] != 1 or "\ufffd" in label(tr):
                raise ValueError("Invalid service label")
            rate = parse_rate(tr)
        except ValueError:
            skipped.append(f"{name} row {pos} ({service or 'unlabelled'})")
            continue
        row = dict(table=name, service=service, **rate)
        if group:
            row["group"] = group
        rows.append(row)
    return rows


def option_rate(tr):
    if (tr.get("class") != "service-options" or len(tr) != 4
            or any(c.tag != "td" or c.attrib for c in tr)):
        raise ValueError("Unexpected service option")
    full, club, service = (price(c) for c in tr[1:])
    if "$" not in full or "$" not in club or service == "Included":
        raise ValueError("Unexpected option marker")
    return dict(full_price=full, club_price=club, with_service=service)


def options(grid, skipped):
    header, *body, foot = grid.findall("./tbody/tr")
    if (any("colspan" in c.attrib for c in header)
            or [label(c) for c in header] != ["", "Full Price", "Club Price", "With Service"]):
        raise ValueError("Changed option columns")
    if label(foot) != "^E-scooter repairs limited to brands available at 99 Bikes":
        raise ValueError("Changed e-scooter restriction")
    groups, rows = [], []
    for tr in body:
        if tr.get("class") == "service-addons-header" and len(tr) == 1 and tr[0].get("colspan") == "4":
            groups.append(label(tr))
            continue
        if not groups:
            raise ValueError("Missing service group")
        rows.append((groups[-1], label(tr[0]) if len(tr) else "", tr))
    if (len(rows) != OPTION_COUNT or len(groups) != GROUP_COUNT or len(set(groups)) != len(groups)
            or set(groups) != {g for g, _, _ in rows} or groups[-1] != "E-Scooters^"
            or any(not g or "\ufffd" in g for g in groups)):
        raise ValueError("Changed repair count or group")
    return verified_rows("All Service Options", rows, option_rate, skipped)


def package_rate(th):
    name = label(th.find(".//span[@class='package-name']"))
    amount = r"((?:from )?\$[1-9][0-9]*(?:\.[0-9]{2})?)"
    match = re.fullmatch(re.escape(name) + " Full Price " + amount + " Club Price " + amount, label(th))
    if not match:
        raise ValueError("Unrecognised package prices")
    return dict(full_price=match[1], club_price=match[2])


def addon_rate(tr):
    if (not len(tr) or tr[0].get("class") != "service-name" or "colspan" in tr[0].attrib
            or any(c.tag != "td" for c in tr)):
        raise ValueError("Changed add-on row")
    values = []
    for c in tr[1:]:
        span = int(c.get("colspan", 1))
        amount = price(c, addon=True)
        if not 1 <= span <= len(PACKAGES) or ("$" in amount) != (c.get("class") == "addon-price-cell"):
            raise ValueError("Invalid add-on span or price")
        values.extend([amount] * span)
    if len(values) != len(PACKAGES):
        raise ValueError("Add-on columns do not match packages")
    return dict(by_package=dict(zip(PACKAGES, values)))


def addons(grid, skipped, packages):
    columns, = grid.findall("./thead/tr")
    titles = [[label(c) for c in th.findall(".//span[@class='package-name']")] for th in columns]
    if (titles != [[]] + [[name] for name in PACKAGES]
            or any(c.tag != "th" or "colspan" in c.attrib for c in columns)):
        raise ValueError("Changed service packages")
    if packages:
        entries = [(None, name, th) for name, th in zip(PACKAGES, columns[1:])]
        return verified_rows("Service Packages", entries, package_rate, skipped)
    body = grid.findall("./tbody/tr")
    start, = [i for i, tr in enumerate(body) if tr.get("class") == "addon-header-row"]
    if body[-1].get("class") != "book-service-row" or not label(body[start]).startswith("Service Add–ons"):
        raise ValueError("Unexpected add-on section")
    rows = [(None, label(tr[0]) if len(tr) else "", tr) for tr in body[start+1:-1]]
    if len(rows) != ADDON_COUNT:
        raise ValueError("Changed add-on count")
    return verified_rows("Service Add–ons", rows, addon_rate, skipped)


def parse(page, skipped=None, packages=False):
    page = visible_html(page, prices=True)
    unstruck_prices(page)
    skipped = [] if skipped is None else skipped
    if (any(s not in page for s in ("</html>", "All prices are in AUD and include GST.",
                                    "^ Standard part / accessory install — eligible to be included in a service."))
            or 'rel="next"' in page):
        raise ValueError("Incomplete page or changed price conditions")
    rows = [] if packages else options(table(page, "all-services-options-table service-options-table"), skipped)
    return rows + addons(table(page, "service-table"), skipped, packages)


def normalise(text):
    text = re.sub(r"\s*/\s*", "/", text)
    return re.sub(r"\b(?:electric |e ?)(bike|scooter)", r"e \1", text)


def matches_repair(query, row):
    group, service = plain(row.get("group")), plain(row["service"])
    if query in service or query in group:
        return True
    term, group, service = normalise(query), normalise(group), normalise(service)
    if term in service or term in group:
        return True
    # The scooter heading is plural and carries a footnote marker.
    if group == "e scooters^":
        return any(term.startswith(prefix) and term[len(prefix):] in service
                   for prefix in ("e scooter ", "e scooters ", "scooter ", "scooters "))
    return False


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="repair, group or exact service package name")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "99 Bikes", licence="No open licence identified")

    try:
        term = plain(parser.parse_args(argv).query)
        if not any(c.isalnum() for c in term):
            raise Invalid("Supply a service or group name")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=2_000_000)
        if final.rstrip("/") != URL.rstrip("/"):
            raise ValueError("Redirected to a different page")
        page = raw.decode("utf-8", "replace")
        packages = term in map(plain, PACKAGES)
        skipped = []
        rows = parse(page, skipped, packages)
        matches = [r for r in rows if matches_repair(term, r)]
        info = dict(meta(), total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    currency="AUD", includes_gst=True, note=NOTE)
        if not matches:
            if skipped:
                return error_envelope(6, "Cannot verify a match in the incomplete schedule.", info)
            return error_envelope(2, "No matching repair or add-on label. Try a shorter term.", info)
        return result_envelope(matches, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, TypeError, ET.ParseError) as exc:
        return error_envelope(6, f"Could not verify workshop rates: {exc}", meta())


def main(argv):
    data = lookup(argv)
    info = data["meta"]
    if "--json" not in argv and info.get("skipped_count"):
        print("Skipped", info["skipped_count"], *info["skipped"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("{returned} of {total} rows | {note}".format(**info))
        for row in data["results"]:
            if row["table"] == "Service Packages":
                print("{table} | {service} | Full {full_price} | Club {club_price}".format(**row))
            elif "by_package" in row:
                print(row["table"], row["service"], *[k + " " + v for k, v in row["by_package"].items()], sep=" | ")
            else:
                print("{table} | {group} | {service} | Full {full_price} | Club {club_price} | "
                      "With Service {with_service}".format(**row))
        print("{source_url} retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
