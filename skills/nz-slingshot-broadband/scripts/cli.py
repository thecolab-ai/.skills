#!/usr/bin/env python3
"""Read monthly Slingshot NZ home broadband cards."""
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

# rel can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>]|$)""", re.I)

BASE = "https://www.slingshot.co.nz/"
PAGES = {"fibre": "fibre-broadband-plans", "wireless": "wireless-broadband-plans", "dsl": "broadband-plans"}
PROMO = BASE + "terms-and-conditions/promotional-terms"
WIRELESS = BASE + "terms-and-conditions/wireless-broadband"
PLAN_HEADING = r'<p class="plan-container__heading plan-container__heading--broadband">(.*?)</p>'
LICENCE = "Slingshot. No open licence identified."
NOTICE = ("NZD per month. Price dates, address availability and actual speeds unknown. "
          "Peak-time figures in Mbps. The MBNZ report date is for speeds only.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.slingshot.co.nz"}, timeout=16, max_bytes=600_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def service_name(value):
    name = plain(value)
    aliases = {"fibre broadband": "fibre", "4g": "wireless", "4g wireless": "wireless",
               "wireless broadband": "wireless", "4g wireless broadband": "wireless",
               "copper": "dsl", "adsl": "dsl", "vdsl": "dsl", "standard broadband": "dsl"}
    return aliases.get(name, name)


def single(pattern, raw):
    matches = re.findall(pattern, raw, re.S)
    require(len(matches) == 1, "Missing or ambiguous plan field")
    return text(matches[0])


def fetch(url):
    page = fetch_text(url)
    require(page.count("</html>") == 1 and not NEXT_PAGE.search(page),
            "Incomplete or paginated page")
    return re.sub(r"<(?:pre|script|style)\b[^>]*>.*?</(?:pre|script|style)>|<!--.*?-->", "", page, flags=re.S)


def promotion():
    page = fetch(PROMO)
    lists = re.findall(r"<ul\b[^>]*>(.*?)</ul>", page, re.S)
    group, = [v for v in lists if "Slingshot broadband discount offers" in v]
    notes = [text(x) for x in re.findall(r"<li>(.*?)</li>", group, re.S)]
    require(len(notes) == group.count("<li") and all(t in text(group) for t in (
        "only available for new Slingshot customers", "Minimum 12-Month contract",
        "not valid with any other offers", "standard broadband pricing will apply",
        "Modem rental is included", "non-return fee of $", "shipping fee of $",
        "early termination fee of $")), "Check promotion conditions")
    return [v for v in notes if not v.startswith("Mobile credits")] + [
        "Rental inclusion conflicts with the plan cards. Confirm modem pricing and offer eligibility."]


def wireless_terms(page):
    terms = text(fetch(WIRELESS))
    _, current = terms.split("Wireless Broadband Terms and Conditions - Effective 19 September 2023")
    require("All rates are inclusive of GST." in current and "4G 300GB Wireless Broadband Plan" in current
            and "4G Unlimited Wireless Broadband Plan" in current, "Check current wireless terms")
    fee = single(r"(\$[0-9]+ modem non return fee)", current)
    policy = single(r"(your usage on the 300GB Plan exceeds .*?Fair Use Policy we may end your plan)", current)
    top_up = single(r"<p>(If you are on a capped plan.*?)</p>", page)
    require(top_up in current and "stopped from using data" in top_up and "GB blocks for $" in top_up,
            "Check wireless top-ups against terms")
    notes = ["Wireless terms effective 19 September 2023. Rates include GST. Free rental with a "
             + fee + " or applicable accessory charge.", "If " + policy + "."]
    # The general billing trigger has a separate schedule for customers moving from fixed broadband.
    has_billing = "Billing commences" in text(page)
    if has_billing:
        billing, = [line for line in map(text, re.findall(r"<li\b[^>]*>(.*?)</li>", page, re.S))
                    if line.startswith("Billing commences")]
        notes.append(billing)
    if has_billing or "moving from a Fixed Broadband Plan" in current:
        switch = single(r"\(b\) An existing customer and are moving from a Fixed Broadband Plan "
                        r"to a Wireless Broadband Plan, (.*?Wireless Broadband Plan fee will be applied\.)", current)
        notes.append("Existing customers moving from fixed to wireless broadband: " + switch)
    if "Fixed Term" in current:
        notes.append(single(r"(If you have signed up to a fixed term Plan,.*?Early Termination Charge\)\.)", current))
    return notes


def common_terms(page, service):
    note, = [text(x) for x in re.findall(r"<small>(.*?)</small>", page, re.S) if "MBNZ" in x]
    require(re.search(r"MBNZ [A-Z][a-z]+ 20\d\d Report", note)
            and re.search(r"Early termination fees \(up to \$\d+\) apply", note), "Check speed and fee notes")
    terms = [note.removesuffix(" Learn more")]
    if service == "wireless":
        require("Wireless Broadband is available on monthly billing only" in page
                and "free rental of our wireless broadband modem" in page
                and "only applicable at the service address" in text(page)
                and 'not eligible for "Bundle & Save" discounts' in text(page), "Check wireless billing")
        terms.extend(wireless_terms(page))
        terms.append("Monthly billing only. Service address restrictions apply. Bundle & Save excluded.")
    else:
        require("Minimum 12 month term" in note, "Check minimum term")
        terms.append(single(r"(\$\d+\.\d\d postage fee applies\.)", page))
        terms.append("GST basis not stated on the plan card.")
        if service == "fibre":
            terms.extend(promotion())
        elif 'id="standard-broadband-faq-accordion"' in page:
            for field in ("collapse-standard-faq-3", "collapse-faq-how-much-vdsl-naked"):
                answer = single(rf'<div id="{field}"[^>]*>\s*<div class="acc-card_body">(.*?)</div>', page)
                require(answer, "Missing copper installation details")
                terms.append(answer)
    return terms


def read_card(card, service, page):
    name = single(PLAN_HEADING, card)
    require(name and card.count('href="#&frequency=Monthly"') == 1
            and len(re.findall(r'href="[^"]*frequency=Monthly"', card)) == 2, "Check monthly plan links")
    price = single(r'<div class="plan-price">(.*?)</div>', card)
    offer = None
    if service == "fibre":
        match = re.fullmatch(r"from \$(\d+\.\d\d) \$(\d+\.\d\d) /month", price)
        require(match and 'class="smaller strikethrough"' in card and 'class="bundle-discounted"' in card,
                "Check fibre price and discount")
        offer = single(r'<span class="joiningCredit10__pill">(.*?)</span>', card)
        discount = re.fullmatch(r"\$(\d+) broadband discount for 12 months", offer)
        require(discount and Decimal(match[1]) - Decimal(match[2]) == Decimal(discount[1])
                and single(r'<h2 class="smaller strikethrough">\$(.*?)</h2>', card) == match[1]
                and single(r'<h2 class="bundle-discounted">\$(.*?)</h2>', card) == match[2], "Check offer")
    else:
        match = re.fullmatch(r"\$(\d+\.\d\d) /month", price)
        require(match and "discounted" not in card, "Check monthly price")
    details = [text(v) for v in re.findall(r"""<div class=["']align-self-center["']>(.*?)</div>""", card, re.S)
               if text(v)]
    require(len(details) in (4, 5) and details[-1] == "12 month term available", "Check card details")
    data, speed, modem = details[:3]
    wireless = service == "wireless"
    suffix = "wireless broadband data" if wireless else "broadband data"
    capped = re.fullmatch(r"([1-9]\d*) GB", name)
    expected = capped[1] + "GB of " if capped else "Unlimited "
    require((capped or name.startswith("Unlimited")) and data == expected + suffix, "Check allowance")
    speed_format = (r"\d+Mbps\* for ADSL and \d+Mbps\* for VDSL" if service == "dsl"
                    else r"Peak time average speeds \d+/\d+Mbps\*")
    require(re.fullmatch(speed_format, speed), "Check advertised speed")
    modem_format = (r"Modem included, \$\d+\.\d\d delivery fee applies\." if wireless else
                    r"Modem not included\. Either BYO, or rent one for just \$\d+/month\.")
    require(re.fullmatch(modem_format, modem), "Check modem terms")
    extra = None
    if service == "dsl" and capped:
        require(len(details) == 5 and "Automatic datablocks" in details[3], "Check automatic data charges")
        extra = details[3] + " Block price unknown."
    else:
        require(len(details) == 4, "Check additional benefits")
        if wireless and capped:
            require(name == "300 GB", "Check wireless cap")
            extra = single(r"<p>(If you are on a capped plan.*?)</p>", page)
    return dict(plan=name, monthly_nzd=match[1], promotional_monthly_nzd=match[2] if offer else None,
                offer=offer, from_price=bool(offer), data=data, cap_terms=extra, speed=speed.replace("*", ""),
                modem=modem, term=details[-1])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("service", type=service_name, choices=PAGES)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        service = parser.parse_args(argv).service
        url += PAGES[service]
        page = fetch(url)
        require(f'id="gtm-{"broadband" if service == "dsl" else service}-"' in page, "Wrong service")
        candidates = re.findall(r'<article [^>]*panel-plans__broadband-plan[^>]*>(.*?)</article>', page, re.S)
        require(page.count("<article ") == page.count("</article>")
                and len(candidates) == len(re.findall(r"<article [^>]*panel-plans__broadband-plan", page))
                and sum(c.count("<span>/month</span>") for c in candidates) == page.count("<span>/month</span>"),
                "Check monthly sections")
        cards = []
        for card in candidates:
            if service == "dsl" and "frequency=Monthly" not in card and "<span>/month</span>" not in card:
                if ("Only available when paying monthly" in text(card)
                        or re.search(r"<span>/(week|fortnight)</span>", card)):
                    continue
            cards.append(card)
        terms = common_terms(page, service)
        names = []
        for card in cards:
            labels = re.findall(PLAN_HEADING, card, re.S)
            if not labels:
                labels = re.findall(r'<p class="plan-container__heading [^"]*">(.*?)</p>', card, re.S)
            names.append(text(labels[0]) if labels else "")
        counts = Counter(plain(name) for name in names if name)
        rows, skipped = [], []
        for i, (name, card) in enumerate(zip(names, cards), 1):
            try:
                require(counts[plain(name)] < 2, "Duplicate plan name")
                rows.append(read_card(card, service, page))
            except ValueError as exc:
                skipped.append(f"card {i} {name} ({exc})")
        require(rows, "No verifiable plans")
        meta = provenance(url, "Slingshot", licence=LICENCE, latest_data=None)
        meta.update(service=service, total=len(cards), returned=len(rows), paging_complete=True,
                    latest_data=None, notice=NOTICE, partial=bool(skipped), skipped=skipped,
                    skipped_count=len(skipped), terms=terms,
                    terms_url={"fibre": PROMO, "wireless": WIRELESS}.get(service))
        return result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        else:
            code = 6
        return error_envelope(code, f"Cannot verify Slingshot plans. {exc}", provenance(url, "Slingshot"),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print("Slingshot", m["service"], m["returned"], "of", m["total"])
        print(NOTICE, *m["terms"], sep="\n")
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            price = "$" + r["monthly_nzd"]
            if r["offer"]:
                price = f"from {price}, promotion from ${r['promotional_monthly_nzd']} ({r['offer']})"
            print(r["plan"], price, r["data"], r["speed"], r["modem"], r["term"], sep=" | ")
            if r["cap_terms"]:
                print(r["cap_terms"])
        if m["terms_url"]:
            print(m["terms_url"])
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
