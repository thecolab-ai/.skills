#!/usr/bin/env python3
"""Read LPG4U Canterbury delivery, swap and cylinder rental prices."""
import argparse
from datetime import datetime
from decimal import Decimal
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://lpg4u.nz/our-services/gas-prices"
TERMS = "https://lpg4u.nz/terms-conditions"
NOTICE = ("Canterbury, NZD including GST. Delivery depends on location. Separate variable surcharges "
          "apply, amounts unknown. Prices and other fees can change. No address quote or final cost.")
MONEY = r"\$([1-9][0-9]{0,4}(?:\.[0-9]{2})?)"
DATE = r"([1-9][0-9]? [A-Z][a-z]+ [0-9]{4})"
WINDOW = rf"Pricing is effective from {DATE} and fixed until ([A-Z][a-z]+ [0-9]{{4}})\."
HIDDEN = re.compile(r"line-through|display\s*:\s*none|visibility\s*:\s*(hidden|collapse)|\bd-none\b", re.I)
# HTML rel is a space-separated list of link types.
PAGING = re.compile(
    r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])"""
    r"""|\bhref\s*=\s*["']?[^"'<>\s]*[?&](?:amp;)?page=\d|load more|pagination""", re.I
)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"lpg4u.nz"}, timeout=15, max_bytes=500_000)
    target = urlsplit(final)
    source = urlsplit(url)
    if (target.scheme != source.scheme or target.hostname != source.hostname or target.query
            or target.path.removesuffix("/") != source.path.removesuffix("/")):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Text(HTMLParser):
    """Keep independent paragraphs and mark withdrawn spans without quoting them."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.parts = None
        self.lines = []
        self.closed = False

    def handle_starttag(self, tag, attrs):
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            if tag == "br" and self.parts is not None:
                self.parts.append(" ")
            return
        attrs = dict(attrs)
        hidden = (tag in {"template", "script", "style", "noscript", "s", "del", "strike"}
                  or "hidden" in attrs or attrs.get("aria-hidden") == "true"
                  or HIDDEN.search(" ".join(v or "" for k, v in attrs.items() if k in ("class", "style")))
                  or (self.stack and self.stack[-1][1]))
        self.stack.append((tag, bool(hidden)))
        if tag in ("p", "h1", "h2"):
            self.parts = []
        if hidden and self.parts is not None:
            self.parts.append(" [unavailable] ")

    def handle_data(self, data):
        if self.parts is not None and self.stack and not self.stack[-1][1]:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "html":
            self.closed = True
        if tag in ("p", "h1", "h2") and self.parts is not None:
            self.lines.append(" ".join("".join(self.parts).split()))
            self.parts = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def read(self, page, heading):
        self.feed(page)
        self.close()
        require(self.closed and self.lines.count(heading) == 1
                and not PAGING.search(page),
                "Missing, paged or truncated source")
        return self.lines


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def paragraph(lines, prefix):
    matches = [line for line in lines if line.startswith(prefix)]
    return matches[0] if len(matches) == 1 else ""


def agreed(*matches):
    if not all(matches):
        return None
    values = {Decimal(match[1]) for match in matches}
    return format(values.pop(), ".2f") if len(values) == 1 else None


def parse(page, terms, today):
    faq = Text().read(page, "LPG gas bottle prices in NZ")
    contract = Text().read(terms, "Agreement For LPG Supply")
    offer = paragraph(faq, "Gas prices can vary")
    zone = paragraph(faq, "With LPG4U you can get")
    city = paragraph(faq, "As of ")
    # Normalise punctuation in fixed wording, never strip a sign from a price.
    faq = [line.replace("’", "'").replace("‘", "'") for line in faq]
    rental = paragraph(faq, "LPG4U's annual bottle rental")
    clause = paragraph(contract, "2.5 ")
    clause = re.sub(r"non[‐‑‒–—]refundable", "non-refundable", clause)
    windows = re.findall(WINDOW, offer + " " + zone)
    require(windows and len(set(windows)) == 1, "Missing or conflicting offer dates")
    start = datetime.strptime(windows[0][0], "%d %B %Y").date()
    end = datetime.strptime(windows[0][1], "%B %Y").date()
    require(start <= today and start < end, "Invalid or future offer window")
    surcharge = re.search(rf"introduced two variable surcharges from {DATE} which are shown as separate line items",
                          paragraph(faq, "Ongoing global market pressures"))
    require(surcharge and paragraph(contract, "6.2 ").startswith("6.2 Prices, rental and other fees may change")
            and "Yes, LPG4U's LPG gas bottle prices include delivery." in faq, "Check delivery and surcharges")
    since = datetime.strptime(surcharge[1], "%d %B %Y").date()
    require(since <= today, "Future surcharge date")
    rows, skipped = [], []

    def add(service, weight, amount, basis, note, source=URL):
        if amount is None:
            skipped.append(service)
        else:
            rows.append(dict(service=service, kg=weight, nzd_incl_gst=amount, basis=basis, note=note, source_url=source))

    delivery = agreed(re.search(rf"and 45kg delivery from {MONEY} incl GST\. \({WINDOW}\)$", offer),
                      re.match(rf"With LPG4U you can get a 45kg gas cylinder delivered from {MONEY} incl GST depending on your delivery zone\. "
                                rf"\({WINDOW}\)", zone),
                      re.fullmatch(rf"As of {start:%B %Y}, a 45kg bottle delivered by LPG4U within the Christchurch "
                                   rf"metropolitan area costs from {MONEY} including GST\.", city))
    add("delivery", 45, delivery, "from, per bottle",
        "Includes delivery. Christchurch metropolitan starting price. Varies by delivery zone.")
    swap = re.match(rf"Gas prices can vary slightly depending on supply\. LPG4U currently offers 9kg bottle swaps "
                    rf"from {MONEY} incl GST \(with your 45kg delivery\) and ", offer)
    add("swap", 9, agreed(swap) if re.search(WINDOW, offer) else None,
        "from, per bottle", "Only with 45kg delivery")
    # Clause 2.5 may list rates for other cylinder sizes in separate sentences.
    upfront = ("2.5 Cylinder rental for the first 12 months under this Agreement is payable in full in advance "
               "at the annual rate and is non-refundable, except where a refund is required by law. "
               "After the first 12 months, you may continue paying annually or choose monthly rental. ")
    rates = paragraph(re.split(r"(?<=\.)\s+", clause), "For 45 kg cylinders,")
    valid = (clause.startswith(upfront) and clause.count("45 kg") == 1
             and rates.startswith("For 45 kg cylinders, the current rates are ")
             and rates.endswith("including GST, unless another rate is agreed with you."))
    yearly = agreed(re.search(rf"Bottle rental is {MONEY} incl GST per bottle per year,", zone),
                    re.match(rf"LPG4U's annual bottle rental is {MONEY} incl GST per cylinder / bottle per year\.", rental),
                    re.match(rf"For 45 kg cylinders, the current rates are {MONEY} per cylinder per year or ", rates))
    monthly = agreed(re.search(rf"or you can pay monthly at {MONEY} incl GST per bottle per month ", zone),
                     re.search(rf"You can pay monthly at {MONEY} incl GST per cylinder / bottle per month ", rental),
                     re.search(rf"per year or {MONEY} per cylinder per month, including GST,", rates))
    add("annual rental", 45, yearly if valid else None, "per cylinder per year",
        "First year payable in full in advance and non-refundable except where legally required. "
        "Rates may differ by agreement.", TERMS)
    annualised = agreed(*(re.search(rf"\(total {MONEY} incl GST per year\)\.", line) for line in (zone, rental)))
    consistent = monthly and annualised and Decimal(monthly) * 12 == Decimal(annualised)
    add("monthly rental", 45, monthly if valid and consistent else None, "per cylinder per month",
        "Available only after the first 12 months. First year payable annually in advance. "
        "Rates may differ by agreement.", TERMS)
    if rows and rows[-1]["service"] == "monthly rental":
        rows[-1]["published_year_total_nzd"] = annualised
    require(rows, "No verified prices")
    for row in rows:
        if row["source_url"] == TERMS:
            refund = ("From the second year of rental, any rental paid in advance for an unused period "
                      "after rental ends will be refunded on a pro rata basis.")
            if refund in clause:
                row["note"] += " From year two, unused prepaid rental is refunded pro rata when rental ends."
            if ("Rental continues until LPG4U-owned Equipment is collected or returned, "
                    "unless collection is delayed by LPG4U." in clause):
                row["note"] += " Rental runs until return or collection unless LPG4U delays collection."
        if row["service"] == "delivery":
            urgent = ("LPG4U doesn't provide after hours call-outs but does offer an urgent delivery "
                      "during normal hours. An urgent delivery fee will apply.")
            if (sum(plain(line) == plain(urgent) for line in faq) == 1
                    and paragraph(contract, "3.9 ").startswith(
                        "3.9 Out-of-schedule, urgent or special call-outs may incur an additional charge.")):
                row["note"] += " No after-hours call-outs. Urgent delivery during normal hours costs extra."
    return rows, skipped, start.isoformat(), end.strftime("%Y-%m"), since.isoformat()


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "LPG4U", licence="© LPG4U")
    meta.update(terms_url=TERMS)
    try:
        parser.parse_args(argv)

        today = datetime.now(NZ).date()
        rows, skipped, start, end, since = parse(fetch_text(URL), fetch_text(TERMS), today)
        notice = NOTICE
        if today.strftime("%Y-%m") == end:
            notice = "Listed end month reached. Exact end date and current prices unknown. " + notice
        elif today.strftime("%Y-%m") > end:
            notice = "Listed price window has ended. Current prices unknown. " + notice
        meta.update(latest_data=start, fixed_until_month=end, surcharge_since=since, surcharge_nzd=None,
                    timezone="Pacific/Auckland", notice=notice, published_at=None, rental_effective_date=None,
                    total=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify LPG4U pricing. {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("LPG4U", m["returned"], "of", m["total"], "prices")
        print(m["notice"])
        print("Bottle prices effective", m["latest_data"], "fixed until", m["fixed_until_month"],
              "| variable surcharges from", m["surcharge_since"], "| rental effective date unknown")
        if m["partial"]:
            print("Partial. Unknown", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["service"], str(row["kg"]) + "kg", "$" + row["nzd_incl_gst"], row["basis"], row["note"], sep=" | ")
            if "published_year_total_nzd" in row:
                print("Published annual total on monthly billing $" + row["published_year_total_nzd"])
        print(TERMS, "clause 2.5 and 6.2")
        print(URL, "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
