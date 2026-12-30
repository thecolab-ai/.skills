#!/usr/bin/env python3
"""Read the NZ Customs eGate list and linked replacement notice."""
import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "New Zealand Customs Service"
LICENCE = "Adapted from Crown copyright New Zealand Customs data under CC BY 4.0."
HOST = "www.customs.govt.nz"
BASE = "https://" + HOST
URL = BASE + "/travel-to-and-from-new-zealand/travel-by-air/egate"
PATH = "/about-us/news/important-notices/wellington-egates-traveller-advisory"
NOTICE = BASE + PATH
REGIONS = ("Oceania", "North America", "South America", "East Asia", "Southeast Asia",
           "Middle East", "Africa", "Europe")
HIDDEN = re.compile(r"<(?:del|s|strike|style|template|noscript)\b|line-through|(?<![\w-])hidden\b|"
                    r"""aria-hidden\s*=\s*['"]?true\b|visually-hidden\b|"""
                    r"display\s*:\s*none|visibility\s*:\s*collapse|opacity\s*:\s*0\b", re.I)


def read_source(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return data.decode("utf-8-sig")


def require(ok):
    if not ok:
        raise ValueError("Unverified field")


def one(pattern, body):
    value, = re.findall(pattern, body, re.S)
    return value


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def plain(value):
    value = unicodedata.normalize("NFD", value.casefold())
    value = "".join(c for c in value if not unicodedata.combining(c) and c not in "'‘’ʼ")
    return " ".join(re.sub("[-‐‑‒–—―−]", " ", value).split())


def visible(fragment):
    return not HIDDEN.search(unescape(fragment)) and "\ufffd" not in fragment


def mark_hidden_content(page):
    """Keep row positions but carry hidden containers into the block visibility checks."""
    containers = {"main", "article", "aside", "section", "div", "details", "ul", "ol", "del", "s", "strike"}
    stack = []

    def mark(match):
        closing, tag = match.groups()
        tag = tag.lower()
        raw = match[0]
        if closing:
            if stack and stack[-1][0] == tag:
                stack.pop()
            return raw
        hidden = bool(stack and stack[-1][1])
        if tag in containers and not raw.endswith("/>"):
            stack.append((tag, hidden or not visible(raw)))
        return raw[:-1] + " hidden>" if hidden and tag not in containers else raw

    return re.sub(r"<(/?)([a-z][a-z0-9]*)\b[^>]*>", mark, page, flags=re.I)


def fetch(url, now, warnings):
    html = read_source(url)
    page = re.sub(r"<!--.*?-->|<(script|svg|style|template|noscript)\b.*?</\1>", "", html, flags=re.S | re.I)
    page = mark_hidden_content(page)
    require(not re.search(r"<h[12]\b[^>]*>\s*[^<>]*(?:scheduled maintenance|service unavailable)", page, re.I))
    require(page.count("</html>") == 1 and not re.search(r"""rel\s*=\s*['"]?next""", page, re.I))
    heading = one(r"<h1\b[^>]*>.*?</h1>", page)
    require(visible(heading) and (clean(heading) == "eGate" if url == URL else "eGates Traveller Advisory" in clean(heading)))
    field = one(r"<span\b[^>]*>Page updated: [^<>]+</span>", page)
    require(visible(field))
    updated = datetime.strptime(clean(field), "Page updated: %I.%M%p %d %B %Y").replace(tzinfo=NZ)
    require(updated <= now and updated.utcoffset() == updated.replace(fold=1).utcoffset())
    if (now - updated).days > 365:
        warnings.append("Page update over a year old, possibly stale: " + url)
    return page, updated.isoformat()


def conditions(page):
    blocks = re.findall(r"<(?:p|li)\b[^>]*>.*?</(?:p|li)>", page, re.S)
    text = "\n".join(clean(b) for b in blocks if visible(b))
    ages = re.findall(r"You can use (?:the eGates|eGate) if you are ([1-9]\d?) years of age or older,? "
                      r"and have an ePassport from", text)
    require(len(ages) == 2 and ages[0] == ages[1])
    airports = one(r"eGates are at ([-\w ,]+) airports for both arriving and departing travellers\.", text)
    require(re.fullmatch(r"[A-Za-z ]+(?:, [A-Za-z ]+)+ and [A-Za-z ]+", airports))
    require("have your passport ready to scan" in text and "have completed a New Zealand Traveller Declaration" in text
            and "when departing New Zealand, you must have your passport and your boarding pass ready." in text)
    require("complete a New Zealand Traveller Declaration (NZTD) before reaching passport control." in text)
    rules = dict(minimum_age_years=int(ages[0]), passport_type="ePassport",
                 airports_arrivals_and_departures=airports,
                 arrivals="Passport and NZ Traveller Declaration completed before passport control.",
                 departures="Passport and boarding pass.")
    # Only associate the print statement with the verified NZTD explanation.
    if ("Your New Zealand Traveller Declaration will be automatically checked:\n"
            "when you scan your passport at the eGate, or\n"
            "when a border officer checks your passport.\n"
            "You do not need to print anything out.") in text:
        rules["declaration_check"] = "Automatic at passport scan or officer check. No printout required."
    return rules


def issuers(page, skipped):
    group = one(r"<h2>Who can use eGates</h2>(.*?)<h2>Using eGates</h2>", page)
    # Europe is a heading after Africa's list, followed by three separate columns.
    tokens = re.split(r"(<h3\b[^>]*>[^<]*</h3>|<ul\b[^>]*>.*?</ul>)", group, flags=re.S)
    blocks = tokens[1::2]
    require(len(blocks) == group.count("<h3") + group.count("<ul"))
    names = [clean(block) for block in blocks if block.startswith("<h3")]
    candidates, columns = [], Counter()
    region, active, total = "", False, 0
    if not re.fullmatch(r"You can use eGate if you are [1-9]\d? years of age or older,? "
                        r"and have an ePassport from one of the below\.", clean(tokens[0])):
        skipped.append("Unverified text before first region")
    for i, block in enumerate(blocks):
        extra = clean(tokens[2 * i + 2])
        prefix = tokens[2 * i]
        if block.startswith("<h3"):
            region = clean(block)
            if extra:
                skipped.append(f"Unverified text after {region} heading")
            active = region in REGIONS and names.count(region) == 1 and visible(prefix + block)
            if not active:
                skipped.append(f"Unverified region heading at block {i+1}")
            continue
        opening, _, body = block.partition(">")
        rows = re.findall(r"<li\b[^>]*>.*?</li>", body, re.S)
        total += len(rows)
        columns[region] += 1
        if extra:
            skipped.append(f"Unverified text after {region} list {columns[region]}")
        if clean(re.sub(r"<li\b[^>]*>.*?</li>", "", body, flags=re.S)):
            skipped.append(f"Unverified text inside {region} list {columns[region]}")
        if not (active and visible(prefix + opening) and rows and (region == "Europe" or columns[region] == 1)
                and len(rows) == body.count("<li") == body.count("</li>")):
            skipped.append(f"List at block {i+1} ({region if region in REGIONS else 'unknown'}, {len(rows)} rows)")
            continue
        for number, row in enumerate(rows, 1):
            name = clean(row)
            if not (visible(row) and re.fullmatch(r"<li\b[^>]*>[^<>]+</li>", row)
                    and re.fullmatch(r"[^\W\d_]+(?:[ '‘’ʼ‐‑‒–—―−-][^\W\d_]+)*", unicodedata.normalize("NFC", name))):
                skipped.append(f"{region} list {columns[region]} row {number}")
            else:
                candidates.append(dict(region=region, issuer=name))
    for region in names:
        if region in REGIONS and columns[region] < (3 if region == "Europe" else 1):
            skipped.append("Missing list for " + region)
    skipped.extend("Missing " + name for name in REGIONS if name not in names)
    counts = Counter(plain(item["issuer"]) for item in candidates)
    records = []
    for item in candidates:
        if counts[plain(item["issuer"])] > 1:
            skipped.append("Duplicate " + item["region"] + " / " + item["issuer"])
        else:
            records.append(item)
    require(records)
    return records, total


MONTH = r"(?:(?:early|mid|late)-)?(?:January|February|March|April|May|June|July|August|September|October|November|December)"


def advisory_context(page):
    paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>.*?</p>", page, re.S) if visible(p)]
    context = {}
    for key, pattern in (
            ("national_schedule", fr"eGates are being replaced across the country through to {MONTH} 20\d\d\."),
            ("future_notices", r"Information on eGate replacements happening at [\w (),'-]+ "
                               r"will be published as Customs website Important Notices in 20\d\d\.")):
        matches = [p for p in paragraphs if re.fullmatch(pattern, p)]
        if len(matches) == 1:
            context[key] = matches[0]
    return context


def notice(page, skipped):
    require(page.count("<table") == 1)
    opening, body = one(r"(<table\b[^>]*>\s*<tbody\b[^>]*>)(.*?)</tbody>\s*</table>", page)
    rows = re.findall(r"<tr\b.*?</tr>", body, re.S)
    require(visible(opening) and rows and len(rows) == body.count("<tr") == body.count("</tr>"))
    header = rows.pop(0)
    require(visible(header) and [clean(t) for t in re.findall(r"<th\b.*?</th>", header, re.S)] ==
            ["Location", "Approximate period of replacement", "What will this mean for travellers?"])
    result = []
    for i, row in enumerate(rows, 1):
        try:
            require(visible(row) and row.count("<td") == 3)
            where, period, effect = [clean(t) for t in re.findall(r"<td\b.*?</td>", row, re.S)]
            require(re.fullmatch(r"[A-Za-z ]+ (?:Arrivals|Departures)", where) and effect
                    and re.fullmatch(fr"{MONTH}(?: - {MONTH})? 20\d\d", re.sub("[‐‑‒–—―−]", "-", period), re.I))
            result.append(dict(location=where, approximate_period=period, published_effect=effect))
        except ValueError:
            skipped.append(f"Advisory row {i}")
    return result, len(rows)


def lookup(args):
    if args not in ([], ["--json"]):
        return error_envelope(2, "Expected only optional --json", provenance(URL, OWNER, licence=LICENCE))
    now = datetime.now(NZ)
    skipped = []
    warnings = ["Published list only. Personal eligibility, entry permission and live availability unknown.",
                "Replacement periods are estimates, may include past dates and can change. Longer queues possible."]
    source = URL
    try:
        page, stamp = fetch(URL, now, warnings)
        rules = conditions(page)
        records, total = issuers(page, skipped)
        require(f'href="{PATH}"' in page)
        source = NOTICE
        advisory, edited = fetch(NOTICE, now, warnings)
        try:
            work, count = notice(advisory, skipped)
            require(work)
        except ValueError:
            work, count = [], None
            skipped.append("Replacement table")
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(source, OWNER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Unverified eGate information, dates or advisory link", provenance(source, OWNER, licence=LICENCE))
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(timezone="Pacific/Auckland", timezone_assumed=True, conditions=rules,
                total=total, returned=len(records), paging_complete=True, partial=bool(skipped), skipped=skipped,
                advisory_url=NOTICE, advisory_updated=edited, replacements=work, replacement_rows=count,
                warnings=warnings, skipped_count=len(skipped), advisory_context=advisory_context(advisory))
    return result_envelope(records, meta)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (["-h"], ["--help"]):
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--json", action="store_true")
        parser.print_help()
        return 0
    data = lookup(args)
    m = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(m["source_url"], data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, "| retrieved", m["retrieved_at"], "| Pacific/Auckland assumed")
        print(LICENCE)
        print(URL, "updated", m["latest_data"])
        print(*m["warnings"], sep="\n")
        if m["partial"]:
            print("Partial. Unknown or skipped", m["skipped_count"], ", ".join(m["skipped"]))
        for key, value in m["conditions"].items():
            print(key.replace("_", " "), value, sep=" | ")
        print(NOTICE, "updated", m["advisory_updated"])
        for paragraph in m["advisory_context"].values():
            print(paragraph)
        print(len(m["replacements"]), "of", m["replacement_rows"] or "unknown", "replacement rows")
        for period in m["replacements"]:
            print(*period.values(), sep=" | ")
        print(m["returned"], "of", m["total"], "issuer rows, no paging")
        for region in REGIONS:
            names = [r["issuer"] for r in data["results"] if r["region"] == region]
            if names:
                print(region, ", ".join(names), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
