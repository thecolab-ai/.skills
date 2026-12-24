#!/usr/bin/env python3
"""Read Hero Internet NZ broadband plans for homes."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.hero.co.nz/unlimited-broadband.html"
LICENCE = "© Hero Internet Ltd. All rights reserved."
NOTICE = ("NZD monthly prices. Effective dates, actual speeds and availability unknown. "
          "The general unlimited claim conflicts with a capped 4G card. Use each card's data terms. "
          "Check installation, network and modem costs with Hero.")
SERVICES = ("fibre", "4g", "dsl")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def single(pattern, raw):
    matches = re.findall(pattern, raw, re.S)
    require(len(matches) == 1, "Missing or ambiguous plan field")
    return text(matches[0])


def modem_terms(page):
    modal, = re.findall(r'<div class="modal fade" id="4g-modem-info"[^>]*>'
                        r'(?:(?!<div class="modal fade").)*?<div class="modal-body">(.*?)</div>',
                        page, re.S)
    terms = re.fullmatch(
        r"(Hero Internet can provide a [^$]+ Modem at a one-off cost of "
        r"\$[1-9]\d*(?:\.\d\d)? \(\$[1-9]\d*\.\d\d incl GST\)\.) "
        r"(Customers may supply their own router however it must be a compatible 4G router \([^)]+\))",
        text(modal))
    require(terms, "Check 4G modem charges and compatibility")
    return list(terms.groups())


def conditions(page, section, fibre):
    modal, = re.findall(r'<div class="modal fade" id="' + section + r'"[^>]*>(.*?)</ul>', page, re.S)
    notes = text(modal)
    require("All prices are in NZ Dollars and exclude GST" in notes, "Check currency or tax basis")
    setup = single(r"<li>(A one-off installation .*?)</li>", modal)
    require(re.fullmatch(r"A one-off installation admin(?: and handling)? fee of \$[1-9]\d* \+GST "
                         r"\(\$[1-9]\d*\.\d\d inc GST\) will also apply for new (?:Fibre )?connections\.?",
                         setup), "Check setup charges")
    if fibre:
        extra = single(r"<li>(Additional \$.*?tail extension.*?)</li>", modal)
        require("per month" in extra and "Chorus" in extra and "Tuatahi" in extra,
                "Check fibre network surcharge")
        caveat = "Terms also mention other speeds and network-specific pricing. Confirm local pricing."
    else:
        extra = single(r"<li>(4G Fixed Wireless Coverage.*?)</li>", modal)
        caveat = "4G coverage note applies to fixed wireless only."
    return [setup, extra, caveat] + ([] if fibre else modem_terms(page))


def read_card(raw, fibre, notes):
    name = single(r"<h3>(.*?)</h3>", raw)
    label = single(r"<h4>(.*?)</h4>", raw)
    price = re.fullmatch(r"\$ ([1-9]\d*(?:\.\d\d)?) / month \(\$([1-9]\d*\.\d\d) incl GST\)", label)
    require(name and price, "Check monthly price fields")
    benefits = [text(item) for item in re.findall(r"<li>(.*?)</li>", raw, re.S)]
    require(len(benefits) == raw.count("<li") == (5 if fibre else 6)
            and "No fixed term contract" in benefits, "Check plan benefits and contract")
    eligibility, speed, data = benefits[:3]
    if fibre:
        service = "fibre"
        require(eligibility == "Residential Only" and name.startswith("Residential ")
                and re.fullmatch(r"\d+Mb down(?:load)?, \d+Mb upload", speed)
                and benefits[-1] == "Coverage areas only", "Check residential fibre plan")
    elif name.endswith("4G Fixed Wireless"):
        service = "4g"
        require(speed in ("Unlimited speed over 4G network", "Up to 100Mb download/upload")
                and benefits[3] == "4G Capable Modem required"
                and raw.count('data-bs-target="#4g-modem-info"') == 1, "Check fixed wireless plan")
    else:
        service = "dsl"
        require(name == "VDSL/ADSL Broadband" and speed == "Speed varies according to area"
                and benefits[3] == "BYO Modem or Router", "Check DSL plan")
    if not fibre:
        require(eligibility == "Business or Residential" and benefits[-1] == "Public IPv4 address included",
                "Changed customer type or inclusions")
    require(data.lower() == "unlimited data" or re.fullmatch(r"[1-9]\d*GB Data Cap", data),
            "Check data limit")
    return dict(plan=name, service=service, monthly_ex_gst=price[1], monthly_inc_gst=price[2],
                eligibility=eligibility, speed=speed, data=data, other_terms=benefits[3:],
                conditions=notes if service != "dsl" else notes[:1])


def parse(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.count("</html>") == 1 and not re.search(r'rel=["\x27]?next', page, re.I),
            "Incomplete or paginated page")
    section, = re.findall(r'<section id="business-fibre"[^>]*>(.*?)</section>', page, re.S)
    titles = re.findall(r"<h2>(.*?)</h2>", section, re.S)
    require([text(t) for t in titles] == ["Business Broadband Pricing Terms", "4G Wireless & DSL Terms",
                                          "Residential Fibre Terms"], "Check plan sections")
    _, wireless, residential = section.split("<h2>")[1:]
    rows, skipped = [], []
    for group, target, fibre in [(wireless, "4g-terms-info", False), (residential, "res-fibre-terms-info", True)]:
        require(f'data-bs-target="#{target}"' in group, "Changed terms link")
        notes = conditions(page, target, fibre)
        cards = re.split(r'<div class="pricing-item(?: featured)?">', group)[1:]
        require(cards and len(cards) == group.count("Sign Up")
                and sum(c.count("<h3>") for c in cards) == group.count("<h3>")
                and all(c.count("Sign Up") == 1 for c in cards), "Missing residential plan")
        for index, card in enumerate(cards, 1):
            try:
                require(card.count('class="gst-incl"') == 1, "Check GST price")
                rows.append(read_card(card, fibre, notes))
            except ValueError:
                titles = re.findall(r"<h3>(.*?)</h3>", card, re.S)
                label = text(titles[0]) if len(titles) == 1 else ""
                skipped.append(label or f"{target} card {index}")
    require((skipped or {r["service"] for r in rows} == set(SERVICES))
            and len({r["plan"] for r in rows}) == len(rows), "Missing service or duplicate plan")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--service", choices=SERVICES)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Hero Internet Ltd", licence=LICENCE, latest_data=None)
    try:
        args = parser.parse_args(argv)
        rows, skipped = parse(nzfetch.fetch_text(URL, allowed_hosts={"www.hero.co.nz"}, timeout=15, max_bytes=500_000))
        selected = [r for r in rows if not args.service or r["service"] == args.service]
        meta = provenance(URL, "Hero Internet Ltd", licence=LICENCE, latest_data=None)
        meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True, latest_data=None,
                    notice=NOTICE, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        require(selected, "No requested plan could be verified")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Hero plan cards. {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("Hero Internet", meta["returned"], "of", meta["total"], "home plans")
        if meta["partial"]:
            print("Partial results. Skipped", meta["skipped_count"], "unverified plans:", ", ".join(meta["skipped"]))
        print(NOTICE)
        shown = set()
        for row in data["results"]:
            if row["service"] not in shown:
                print(row["service"].upper(), *row["conditions"], sep=" | ")
                shown.add(row["service"])
            print(row["plan"], "| ex GST", row["monthly_ex_gst"], "| incl GST", row["monthly_inc_gst"],
                  "|", row["speed"], "|", row["data"], "|", " | ".join(row["other_terms"]))
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
