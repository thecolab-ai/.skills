#!/usr/bin/env python3
"""Read the NSW Department of Education's public school salary and casual scales."""
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "education.nsw.gov.au"
URL = "https://education.nsw.gov.au/teach-nsw/jobs-and-employment/salary-of-a-teacher"
LICENCE = "© State of New South Wales (Department of Education), 2023. CC BY 4.0 with exclusions."
ANNUAL = "Temporary and permanent teacher salaries"
DAILY = "Casual teaching rates"
END = "More about teacher salaries and salary determination"
SALARIES = ([f"Step {i} Graduate Teacher (Year {i})" for i in (1, 2)] +
            [f"Step {i} Proficient Teacher (Year {i})" for i in range(3, 7)] +
            ["Step 7 Proficient Teacher (Top of scale)", "Highly Accomplished / Lead Teacher",
             "Assistant Principal or Head Teacher", "Deputy Principal", "Principal (P5)", "Executive Principal"])
CASUAL = [f"Casual Teacher {i}" for i in (1, 2, 3)]
# The first casual rate is checked against the graduate introduction in section().
ROLE_ALIASES = {"principal p5": "Principal (P5)", "casual graduate": CASUAL[0],
                "graduate casual": CASUAL[0], **{f"casual {i}": role for i, role in enumerate(CASUAL, 1)}}
CAVEAT = ("Selected roles only. Individual step and effective pay period unknown. "
          "The 2024 award lists Executive Principal under Connected Communities.")
HIDDEN = re.compile(r"<(?:script|template|style|del|strike|s|noscript)\b|\ufffd|\bhidden\b|line-through|"
                    r"display\s*:\s*none|visibility\s*:\s*hidden|\b(?:rowspan|colspan)\b", re.I)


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


def require(ok, message):
    if not ok:
        raise ValueError(message)


def visible_text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


class Visibility(HTMLParser):
    """Check table ancestors including wrappers outside the heading boundaries."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.inactive = []

    def handle_starttag(self, tag, attrs):
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        hidden = bool(HIDDEN.search(html.unescape(self.get_starttag_text())))
        self.stack.append((tag, hidden))
        if tag == "table":
            self.inactive.append(any(flag for _, flag in self.stack))

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def section(body, daily, graduate, inactive):
    expected = CASUAL if daily else SALARIES
    period = "day" if daily else "year"
    if inactive:
        return [], ["inactive " + label for label in expected]
    prefix, data, suffix = re.split(r"</?tbody\b[^>]*>", body)
    require(body.count("<table") == body.count("</table>") == 1 and "<table" in prefix
            and "</table>" in suffix, "missing or ambiguous salary table")
    headers = [visible_text(v) for v in re.findall(r"<th\b[^>]*>(.*?)</th>", prefix, re.S)]
    require(headers == (["Scale*", "Rate (daily)"] if daily else ["Earning scale", "", ""]),
            "changed salary headers")
    pattern = r"<tr\b[^>]*>.*?</tr>"
    blocks = re.findall(pattern, data, re.S)
    require(not re.sub(pattern, "", data, flags=re.S).strip() and len(blocks) == data.count("<tr"),
            "damaged row boundaries")
    # Keep wrapper attributes while checking for a hidden table or replaced context.
    outer = re.sub(pattern, "", data, flags=re.S)
    # Each table has one associated paragraph before the next section's wrappers.
    context = body.replace(data, outer, 1)
    context = context[:context.index("</p>", context.index("</table>"))]
    require(not HIDDEN.search(html.unescape(context)), "unverified table context")
    found, failed = {}, []
    for pos, block in enumerate(blocks, 1):
        try:
            require(not HIDDEN.search(html.unescape(block)), "hidden or damaged row")
            cells = [visible_text(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)]
            require(len(cells) == (2 if daily else 3) and len(cells) == block.count("<td")
                    and not any(cells[2:]) and visible_text(block) == " ".join(cells[:2]), "changed cells")
            label, price = cells[:2]
            require(label in expected, "unknown classification")
            require(re.fullmatch(r"\$[1-9]\d{2}\.\d\d" if daily else r"\$[1-9]\d{1,2},\d{3}", price),
                    "changed amount")
            found.setdefault(label, []).append(price)
        except ValueError as exc:
            failed.append(f"{period} row {pos} ({exc})")
    rows, skipped, missing = [], [], []
    for label in expected:
        prices = found.get(label, [])
        if not prices:
            missing.append("missing " + label)
        elif len(prices) > 1:
            skipped.extend("duplicate " + label for _ in prices)
        elif label == CASUAL[0] and prices[0] != graduate:
            skipped.append(label + " (graduate rate disagrees with introduction)")
        else:
            rows.append(dict(role=label, amount_aud=prices[0][1:].replace(",", ""), per=period))
    for i in range(max(len(missing), len(failed))):
        skipped.append(" / ".join(failed[i:i+1]+missing[i:i+1]))
    return rows, skipped


def parse(page, now):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if re.search(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?:\s|["'])|next(?=[\s>]))""", page, re.I):
        raise ValueError("Unexpected pagination in source page")
    require("<title>Salary of a teacher</title>" in page and "</html>" in page and "<!--" not in page, "missing or paged salary guide")
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    require(re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?\+(?:10|11):00", stamp),
            "unknown page date format")
    modified = datetime.fromisoformat(stamp)
    require(modified <= now and modified.utcoffset() == modified.astimezone(ZoneInfo("Australia/Sydney")).utcoffset(),
            "future or inconsistent page time")
    sections = re.split("|".join(f"<h2>{s}</h2>" for s in (ANNUAL, DAILY, END)), page)
    require(len(sections) == 4 and page.index(ANNUAL) < page.index(DAILY) < page.index(END),
            "changed guide sections")
    annual, daily = sections[1:3]
    award = r"Crown Employees \(Teachers in Schools and Related Employees\) Salaries and Conditions Award 20\d\d"
    title, = re.findall(award, visible_text(annual))
    require(re.findall(award, visible_text(daily)) == [title], "conflicting awards")
    (year, graduate), = re.findall(r"As of (20\d\d), new graduates start on (\$[0-9.]+) per day", visible_text(daily))
    require(int(year) <= modified.year and int(title[-4:]) <= int(year), "inconsistent rate year")
    terms = ["Rates include a loading to account for sick leave and holiday pay.",
             "Salary progression to reflect current accreditation requirements."]
    require(all(t in visible_text(daily) for t in terms), "check casual conditions")
    visibility = Visibility()
    visibility.feed(page)
    visibility.close()
    annual_hidden, daily_hidden = visibility.inactive
    rows, skipped = section(annual, False, graduate, annual_hidden)
    rates, errors = section(daily, True, graduate, daily_hidden)
    rows.extend(rates)
    skipped.extend(errors)
    require(rows, "no verified rates")
    stale = now - modified > timedelta(days=400) or now.astimezone(ZoneInfo("Australia/Sydney")).year > int(year)
    return rows, dict(latest_data=modified.date().isoformat(), page_modified=stamp, casual_year=year,
                      date_basis="Page modification in NSW. No exact pay commencement date on this page.",
                      award=title, casual_conditions=terms, warning=CAVEAT, currency="AUD",
                      stale_warning="Check for newer salary rates" if stale else None, paging_complete=True,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, total=len(rows)+len(skipped))


def run(argv):
    meta = provenance(URL, "NSW Department of Education", licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--role", help="part of a scale label, such as Step 5, Principal or Casual Teacher 2")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.role) if args.role is not None else None
        if term is not None and (not term or not term.isprintable()):
            raise Invalid("Enter a nonblank role or scale label")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1500000)
        if final not in (URL, URL + "/"):
            raise ValueError("Unexpected salary guide redirect")
        page = body.decode("utf-8")
        rows, details = parse(page, datetime.now(timezone.utc))
        if term in ROLE_ALIASES:
            selected = [r for r in rows if r["role"] == ROLE_ALIASES[term]]
        else:
            selected = [r for r in rows if not term or term in plain(r["role"])]
        meta.update(details, returned=len(selected))
        if not selected:
            if meta["partial"]:
                return error_envelope(6, "Skipped rates may match the role", meta)
            raise Invalid("No matching role")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Unverified salary guide: {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(m["publisher"], LICENCE, URL, "Retrieved " + m["retrieved_at"], m["award"], sep="\n")
        print(m["page_modified"], m["date_basis"], m["warning"])
        print("Casual rates", m["casual_year"], *m["casual_conditions"])
        print(m["returned"], "of", m["total"], "rates on one page")
        if m["stale_warning"]:
            print(m["stale_warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["role"], "• AUD", r["amount_aud"], "per", r["per"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
