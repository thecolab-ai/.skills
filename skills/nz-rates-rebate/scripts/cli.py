#!/usr/bin/env python3
"""Read current rates rebate figures and application requirements from Govt.nz."""
import argparse
import html
from html.parser import HTMLParser
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Govt.nz (Public Service Commission)"
SITE = "https://www.govt.nz"
BASE = SITE + "/browse/housing-and-property/getting-help-with-housing/getting-a-rates-rebate/"
PAGES = {
    "application": ("rates-rebate-application-form/", "Apply for a rates rebate: application forms"),
    "eligibility": ("eligibility/", "Who is eligible to get a rates rebate"),
    "maximum": ("what-is-a-rates-rebate/", "What is a rates rebate"),
}
LICENCE = "New Zealand Crown, Govt.nz, CC BY 4.0 unless excepted"
NOTE = ("Amounts are in NZD. Thresholds concern the maximum rebate. Higher incomes may still qualify "
        "for less. Rates, dependants, ownership and living arrangements also matter. "
        "The council assesses eligibility and amount. No personal assessment.")
TIME = r'<time datetime="(\d{4}-\d{2}-\d{2})">([^<]+)</time>'


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated source field.")
    return matches[0]


def day(pair):
    iso, label = pair
    stamp = datetime.strptime(label, "%d %B %Y").date()
    if stamp.isoformat() != iso:
        raise ValueError("Displayed and machine dates disagree.")
    return stamp


def amount(text, prefix):
    raw = one(re.escape(prefix) + r" \$([1-9]\d{0,2}(?:,\d{3})*)(?= (?:and get|may still) |\.(?: |$))", text)
    return int(raw.replace(",", ""))


def period(application, eligibility, today):
    intro = one(r'<p class="page-description">(.*?)</p>', application)
    if "current rating year period" not in intro or "Your application is due to the council by" not in intro:
        raise ValueError("Unrecognised application period.")
    start, end, due = map(day, re.findall(TIME, intro))
    if not start <= today <= end or due != end:
        raise ValueError("Expired, future or inconsistent rating year or deadline.")
    rating = one(r"<p>You need to find out how much rates you pay during the (.*?)</p>", eligibility)
    tax = one(r"<p>To work out your total household income before tax, (.*?)</p>", eligibility)
    income_start, income_end = map(day, re.findall(TIME, tax))
    if (list(map(day, re.findall(TIME, rating))) != [start, end] or "last tax year" not in tax
            or not income_start < income_end < start or income_end.year != start.year):
        raise ValueError("Inconsistent rating or income periods.")
    return dict(rating_from=start.isoformat(), rating_to=end.isoformat(), due_to_council=due.isoformat(),
                income_from=income_start.isoformat(), income_to=income_end.isoformat())


def amounts(overview, eligibility):
    maximum = one(r"<p>(The maximum rebate you can get is [^<]+)</p>", overview)
    thresholds = one(r"<h3>How much you can earn</h3>(.*?)<h3>", eligibility)
    general, gold = thresholds.split('<h4 id="supergold-cardholders">SuperGold cardholders can earn more</h4>')
    if ("all or only part" not in maximum or any("may still get a rebate" not in part or
            "maximum rebate amount" not in part for part in (general, gold))):
        raise ValueError("Changed rebate qualifications.")
    standard = amount(general, "Eligible households can have income up to")
    special = amount(gold, "SuperGold cardholders and their households can have income up to")
    if special != amount(gold, "Cardholders with households whose income is more than"):
        raise ValueError("Conflicting SuperGold thresholds.")
    return dict(maximum_rebate_nzd=amount(maximum, "The maximum rebate you can get is"),
                household_income_for_maximum_nzd=standard, supergold_household_income_for_maximum_nzd=special)


def forms(pages, dates):
    paths = {}
    for name, page in pages.items():
        paths[name] = set(re.findall(r'href="(/assets/Documents/Housing-and-property/[A-Za-z0-9-]+\.pdf)"', page))
    form, = set.intersection(*paths.values())
    start, end = dates["rating_from"][:4], dates["rating_to"][:4]
    if not re.fullmatch(rf"/assets/Documents/Housing-and-property/Rates-Rebates-application-form-{start}-{end}-?\.pdf", form, re.I):
        raise ValueError("Application form does not match the rating year.")
    links = {"application": SITE + form}
    for topic in ("retirement-village", "company-share-apartment"):
        path, = [p for p in paths["application"] if p.endswith("declaration-" + topic + ".pdf")]
        links[topic] = SITE + path
    checklist = one(r"Your application must include:</p>\s*<ul>(.*?)</ul>", pages["application"])
    items = [html.unescape(item) for item in re.findall(r"<li>([^<]+)</li>", checklist)]
    if len(items) != 4 or re.sub(r"<li>[^<]+</li>", "", checklist).strip() or not all(i.strip() for i in items):
        raise ValueError("Changed application checklist.")
    return dict(form_links=links, application_documents=items)


def application_notes(pages, links):
    """Report only uniquely identifiable source paragraphs, independently of the figures."""
    patterns = {
        "household_income": ("eligibility", r"<p>(If you live with a joint homeowner,[^<]+dependants[^<]+)</p>"),
        "annual_application": ("maximum", r"<h2>How to get the rebate every year</h2>\s*<p>([^<]+)</p>"),
        "delivery": ("application", r"<h2>Give your application to the council</h2>\s*<p>([^<]+)</p>"),
    }
    for key in ("retirement-village", "company-share-apartment"):
        heading = " ".join(key.rsplit("-", 1))
        path = re.escape(links[key].removeprefix(SITE))
        patterns[key] = ("application", rf"<h3>If you live in a {heading}</h3>\s*<p>(You and [^<]+)</p>"
                         rf'\s*<ul>\s*<li><a href="{path}"')
    notes, skipped = {}, []
    for field, (source, pattern) in patterns.items():
        matches = re.findall(pattern, pages[source])
        note = html.unescape(matches[0]).strip() if len(matches) == 1 else ""
        if note:
            notes[field] = note
        else:
            skipped.append(f"{source}: {field}")
    return notes, skipped


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(key == "rel" and value and "next" in value.casefold().split() for key, value in attrs):
            raise ValueError("Unexpected pagination")

    def check(self, page):
        try:
            self.feed(page)
            self.close()
        except AssertionError as exc:
            raise ValueError("Malformed HTML declaration") from exc


def run(argv):
    meta = provenance(BASE, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--json", action="store_true")
        parser.parse_args(argv)
        pages, sources = {}, {}
        today = nztime.now().date()
        for key, (path, title) in PAGES.items():
            url = BASE + path
            meta = provenance(url, OWNER, licence=LICENCE)
            body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.govt.nz"}, timeout=15, max_bytes=500_000,
                                                expect_json=False)
            if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
                raise ValueError("Unexpected source page redirect")
            page = body.decode("utf-8", "replace")
            PagingGuard().check(page)
            # A commented-out section is not published guidance.
            page = re.sub(r"<!--.*?-->", " ", page, flags=re.S)
            if (page.count("</html>") != 1 or "\ufffd" in page
                    or one(r"<h1 [^>]+>([^<]+)</h1>", page) != title):
                raise ValueError("Incomplete or unexpected Govt.nz page.")
            updated = day(one("Last updated " + TIME, page))
            pages[key] = page
            sources[key] = provenance(url, OWNER, licence=LICENCE, latest_data=updated.isoformat())
        dates = period(pages["application"], pages["eligibility"], today)
        stamps = [s["latest_data"] for s in sources.values()]
        if any(not dates["rating_from"] <= stamp <= today.isoformat() for stamp in stamps):
            raise ValueError("Source update outside the current rating period to date.")
        row = dict(**dates, **amounts(pages["maximum"], pages["eligibility"]), **forms(pages, dates))
        row["application_notes"], skipped = application_notes(pages, row["form_links"])
        meta = provenance(BASE, OWNER, licence=LICENCE, latest_data=max(stamps))
        meta.update(sources=sources, date_basis="Most recent of the three page updates, NZ dates",
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                    currency="NZD", note=NOTE, total=1, returned=1, paging_complete=True)
        return result_envelope([row], meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify Govt.nz rates rebate information: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        print(OWNER, "|", LICENCE)
        print(NOTE)
        for source in out["meta"]["sources"].values():
            print("{source_url} | updated {latest_data} NZ | retrieved {retrieved_at}".format(**source))
        row, = out["results"]
        print("Rating year {rating_from} to {rating_to} | council deadline {due_to_council}".format(**row))
        print("Household income before tax {income_from} to {income_to}".format(**row))
        print("Maximum rebate NZD {maximum_rebate_nzd} | household income for maximum NZD "
              "{household_income_for_maximum_nzd} | SuperGold NZD {supergold_household_income_for_maximum_nzd}"
              .format(**row))
        print(*row["application_documents"], *row["form_links"].values(), sep="\n")
        for topic, note in row["application_notes"].items():
            print(topic.replace("_", " "), note, sep=" | ")
        if out["meta"]["partial"]:
            print("Unverified notes", out["meta"]["skipped_count"], *out["meta"]["skipped"], file=sys.stderr)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
