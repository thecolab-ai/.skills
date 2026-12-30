#!/usr/bin/env python3
"""Read the winter season pass comparison and pricing tabs at Cardrona."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

URL = "https://cardrona-treblecone.com/passes/season-passes"
TERMS = "https://cardrona-treblecone.com/terms-conditions"
OWNER = "Cardrona and Treble Cone"
TABS = ("unlimited", "saver")
DROPS = ["Drop One", "Drop Two", "Drop Three", "Drop Four"]
NOTICE = ("Published release prices only, including past and future offers. Availability and eligibility unknown. "
          "Sale buttons apply to a release, not every age group. Dates local to Pacific/Auckland. "
          "The comparison is a summary. Instalments can vary by purchase date. Check the detailed terms. "
          "Check student timing. The FAQ and terms differ on age cutoffs. Saver savings claims conflict.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def unaccented(text):
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")


def plain(text):
    """Normalise typography for comparing labels only."""
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", unaccented(text)).casefold().split())


def pass_kind(value):
    return plain(value).removesuffix(" season pass").removesuffix(" pass")


def release_name(value):
    # Keep a numeric sign distinct from a dash between words in a label.
    numeric = unaccented(value).strip()
    label = plain(value)
    for number, name in enumerate(DROPS, 1):
        if numeric == str(number) or label in (plain(name), f"drop {number}"):
            return name
    raise InputError("Choose Drop One to Drop Four or 1 to 4")


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"cardrona-treblecone.com"}, timeout=15,
                                         max_bytes=1_500_000, expect_json=False)
    if final != url:
        raise ValueError("Unexpected redirect")
    return body.decode("utf-8", "replace")


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or corrupt text")
    return " ".join(value.replace("\u200d", "").split())


def rich(node):
    if node["nodeType"] == "text":
        return node["value"]
    return " ".join(rich(child) for child in node["content"])


def terms(page):
    if "</html>" not in page:
        raise ValueError("Truncated terms")
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.S | re.I)
    body = text(html.unescape(re.sub(r"<[^>]*>", " ", page)))
    if "All prices are in New Zealand dollars (NZD) and include GST" not in body:
        raise ValueError("Currency or tax basis changed")
    date_rule, = re.findall(r"16\.1 .*?a\. (Winter Season passes,.*?); b\.", body)
    categories, = re.findall(r"16\.2 The lift pass categories are: (.*?) Photos and identification 16\.4", body)
    if "age as at" not in date_rule or "Student" not in categories or "16.3" not in categories:
        raise ValueError("Age terms changed")
    return [date_rule, categories]


def column_date(column):
    value = text(column["sys"]["updatedAt"])
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not value.endswith("Z") or stamp > datetime.now(timezone.utc):
        raise ValueError("Invalid column update date")
    return value


def breakdown(panel, kind, highlighted, adult):
    tabs = panel["tabs"]
    if [tabs["firstTabText"], tabs["secondTabText"]] != ["Unlimited", "Saver"]:
        raise ValueError("Changed pass types")
    heading, *columns = panel["columnItems"]
    labels = heading["lineItems"]
    if heading["title"] != "Age groups" or [v["price"] for v in labels] != ["Adult:", "Child:", "Student:", "Senior:"]:
        raise ValueError("Changed age columns")
    categories = [label["price"][:-1] + " " + text(label["offer"]) for label in labels]
    group = [c for c in columns if isinstance(c, dict) and c.get("tabValue") == kind]
    if len(columns) not in (7, 8) or len(group) > len(DROPS):
        raise ValueError("Changed pricing layout")
    rows, skipped = [], []
    for name in DROPS:
        try:
            c, = [col for col in group if col.get("title") == name]
            sale = text(c["ctaText"])
        except (ValueError, KeyError, TypeError):
            skipped.append(name)
            continue
        if (sale == "Book Now") != (name == highlighted):
            raise ValueError("Comparison and release labels disagree")
        try:
            if len(c["lineItems"]) != len(labels):
                raise ValueError("Missing price")
            prices = {}
            for category, item in zip(categories, c["lineItems"]):
                value = text(item["price"])
                if not re.fullmatch(r"\$[1-9]\d{0,2}(?:,\d{3})*|N/?A", value):
                    raise ValueError("Unrecognised price or unavailable marker")
                prices[category] = value
            if name == highlighted and prices[categories[0]] != adult:
                raise ValueError("Adult price disagrees with comparison")
            row = dict(release=name, note=text(c["subtitle"]) if c.get("subtitle") else None,
                       sale_label=sale, prices=prices, updated=column_date(c))
        except (ValueError, KeyError, TypeError):
            skipped.append(name)
            continue
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable price releases")
    return rows, skipped


def payment_details(sections):
    """The optional purchase schedule is separate from the comparison and prices."""
    try:
        plan, = [item for section in sections if section["__typename"] == "SectionHalfImage"
                 for item in (section.get("accordion") or []) if isinstance(item, dict)
                 and item.get("title") == "Interest-free payment plans"]
        return text(rich(plan["description"]))
    except (ValueError, KeyError, TypeError):
        return None


def parse(page, kind, today):
    if "</html>" not in page or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Incomplete or paginated pass page")
    raw, = re.findall(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)
    sections = json.loads(raw)["props"]["pageProps"]["currentCmsPage"]["cmsPageSections"]
    comparisons = [s for s in sections if s["__typename"] == "SectionPricingBreakdown"]
    overview, = [s for s in comparisons if s.get("tabs") is None]
    panel, = [s for s in comparisons if s["title"] == "Pricing Breakdown"]
    header, *passes = overview["columnItems"]
    fields = [line["offer"] for line in header["lineItems"]]
    if fields[:5] != ["Best for", "Mountains", "Season included", "Blackout dates", "Payment plan"] or len(fields) != 6:
        raise ValueError("Changed comparison fields")
    column, = [p for p in passes if p["title"] == kind.title() + " Pass"]
    _, mountains, winter, blackout, payment, current = column["lineItems"]
    season = text(winter["price"])
    if not re.fullmatch("Winter [0-9]{2}", season):
        raise ValueError("Unexpected season")
    year = 2000 + int(season[-2:])
    if year < today.year or year > today.year + 1 or (year == today.year and today.month > 10):
        raise ValueError("Expired or unexpected winter")
    match = re.fullmatch(r"Drop ([1-4]) price", fields[-1])
    if not match:
        raise ValueError("Unrecognised comparison release")
    rows, skipped = breakdown(panel, kind, DROPS[int(match[1]) - 1], current["offer"])
    faq, = [s["accordion"] for s in sections if s["__typename"] == "SectionFaq"]
    details = []
    topics = [f"What are the season dates for Winter {year}?", f"What are the blackout dates for Winter {year}?",
              "When will student season passes go on sale?", "When are Saver Season Passes available to purchase until?",
              "When do I need to turn 65 to be eligible for a Senior Season Pass?", "Do adults over 75 need a lift pass?"]
    for topic in topics:
        answer, = [text(rich(q["description"])) for q in faq if text(q["title"]) == topic]
        details.append(answer)
    return rows, dict(pass_type=kind, winter=year, mountains=text(mountains["price"]),
                      payment_plan_details=payment_details(sections),
                      payment_plan=text(payment["price"]), skipped=skipped, skipped_count=len(skipped),
                      blackout=text(blackout["price"]), comparison_updated=column_date(column),
                      season_and_pass_notes=details)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", type=pass_kind, choices=TABS)
    parser.add_argument("--release", type=release_name, help="release name or number 1 to 4")
    parser.add_argument("--category", type=plain, choices=("adult", "child", "student", "senior"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        rows, fields = parse(fetch(URL), args.kind, nztime.now().date())
        conditions = terms(fetch(TERMS))
        meta = provenance(URL, OWNER, licence="Copyright " + OWNER, latest_data=max(r["updated"] for r in rows))
        notice = NOTICE
        if fields["skipped"]:
            notice += f' Skipped {fields["skipped_count"]} unverifiable releases: ' + ", ".join(fields["skipped"]) + "."
        if args.release:
            rows = [r for r in rows if r["release"] == args.release]
        if args.category:
            for row in rows:
                row["prices"] = {k: v for k, v in row["prices"].items() if plain(k.split()[0]) == args.category}
        meta.update(**fields, terms_url=TERMS, age_terms=conditions, notice=notice, currency="NZD incl GST",
                    total=len(DROPS), returned=len(rows), paging_complete=True, partial=bool(fields["skipped"]))
        if not rows:
            raise ValueError(f"{args.release} could not be verified. " + notice)
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message, retry = 6, f"Cannot verify season passes: {exc}", None
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print("{pass_type} Winter {winter} | {mountains} | Blackouts {blackout}".format(**fields))
            print("Payment plan (comparison):", fields["payment_plan"])
            if fields["payment_plan_details"]:
                print(fields["payment_plan_details"])
            print(notice, f"{len(rows)} of {len(DROPS)} releases | NZD incl GST", sep="\n")
            for row in rows:
                print(row["release"], row["note"] or "", row["sale_label"], "edited", row["updated"])
                print(" | ".join(f"{key} {price}" for key, price in row["prices"].items()))
            print(*fields["season_and_pass_notes"], TERMS, *conditions, sep="\n")
            print(URL, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(f"{URL} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
