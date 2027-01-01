#!/usr/bin/env python3
"""Read Hato Hone St John's emergency ambulance charges or annual membership fees."""
import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

HOST = "www.stjohn.org.nz"
OWNER = "Hato Hone St John"
URL = {
    "charges": ("https://www.stjohn.org.nz/what-we-do/st-john-ambulance-services/"
                "about-emergency-ambulance-services/ambulance-charges-explained/"),
    "membership": "https://www.stjohn.org.nz/support-us/ambulance-membership2/questions/",
}
TERMS = "https://www.stjohn.org.nz/shop/terms-conditions-and-policies/"
LIMIT = ("Published schedule only. Eligibility, dispatch and individual bills unknown. "
         "Membership exclusions apply. Check the terms, especially for medical alarms and accident cover.")
MONEY = r"\$([0-9]+(?:\.[0-9]{2})?)"
DATE = r"(\d{1,2} [A-Za-z]+ \d{4})"
HIDDEN = re.compile(r"<(?:s|strike|del|script|template|style)\b|<[^>]*(?:\bhidden\b|display\s*:\s*none|line-through)|\ufffd", re.I)

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])""", re.I)


class VisiblePage(HTMLParser):
    """Mask hidden content before extracting tables, paragraphs and FAQ answers."""

    def visible(self, page):
        self.offsets = [0] + [m.end() for m in re.finditer("\n", page)]
        self.depth = 0
        self.ranges = []
        self.feed(page)
        self.close()
        if self.depth:
            raise ValueError("Unclosed hidden section")
        parts, pos = [], 0
        for start, end in self.ranges:
            # Leave a marker so an interrupted fee or phone is still rejected.
            parts.extend((page[pos:start], "<span hidden></span>"))
            pos = end
        return "".join(parts) + page[pos:]

    def position(self):
        line, column = self.getpos()
        return self.offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        if self.depth:
            if tag == self.container:
                self.depth += 1
        elif tag in {"script", "style", "template", "s", "del", "strike"} or (
                tag in {"html", "body", "main", "section", "article", "div", "aside", "dl"}
                and any(k == "hidden" or (k == "style" and re.search(r"display\s*:\s*none|line-through", v or "", re.I))
                        for k, v in attrs)):
            self.container, self.depth = tag, 1
            self.start = self.position() + len(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if self.depth and tag == self.container:
            self.depth -= 1
            if not self.depth:
                self.ranges.append((self.start, self.position()))


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Compare FAQ titles without changing the displayed text."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def checked(raw, *phrases):
    label = clean(raw)
    if HIDDEN.search(html.unescape(raw)) or not label or not all(p in label for p in phrases):
        raise ValueError("Unverified " + (phrases[0] if phrases else "text"))
    return label


def extract_table(section):
    (table,) = re.findall(r"<table\b.*?</table>", section, re.S)
    blocks = re.findall(r"<tr\b.*?</tr>", table, re.S)
    if (section.count("<table") != 1 or section.count("</table>") != 1
            or len(blocks) != table.count("<tr") or table.count("</tr>") != len(blocks)
            or HIDDEN.search(html.unescape(re.sub(r"<tr\b.*?</tr>", "", section, flags=re.S)))):
        raise ValueError("Hidden or incomplete fee table")
    return blocks


def pair(block):
    cells = re.findall(r"<td\b.*?</td>", block, re.S)
    if len(cells) != 2 or block.count("<td") != 2 or re.search(r"rowspan|colspan", block):
        raise ValueError("Expected two cells")
    if checked(block) != clean(" ".join(cells)):
        raise ValueError("Unexpected content in fee row")
    return tuple(map(checked, cells))


def collect(blocks, group, expected, decode, results, skipped):
    found = {}
    failed = []
    for pos, block in enumerate(blocks, 1):
        try:
            name, row = decode(*pair(block))
        except ValueError:
            failed.append(f"{group} row {pos}")
            continue
        if name is not None:
            found.setdefault(name, []).append(row)
    missing = []
    for name in expected:
        matches = found.get(name, [])
        if len(matches) == 1:
            results.append(matches[0])
        elif matches:
            skipped.extend(f"{group} duplicate {name}" for _ in matches)
        else:
            missing.append(f"{group} missing {name}")
    # Report unmatched slots and bad source rows without counting the same gap twice.
    for i in range(max(len(failed), len(missing))):
        skipped.append(" / ".join(failed[i:i + 1] + missing[i:i + 1]))


def charges(page):
    (change,) = re.findall(r"<p\b[^>]*>\s*<span>From [^<]+Part Charge[^<]+</span>\s*</p>", page)
    notice = re.match("From " + DATE + ", the Part Charge will increase from " + MONEY
                      + " to " + MONEY + r"(?:\.(?=\s|$)|$)", checked(change))
    if not notice:
        raise ValueError("Unverified part charge change notice")
    stamp, _, rate = notice.groups()
    section, = re.findall(r"<h2>How much do I pay\?</h2>(.*?)<h2>", page, re.S)
    intro, *parts = re.split(r"(<h3\b.*?</h3>)", section, flags=re.S)
    checked(intro, "The following charges apply", "permanent resident", "work visa", "Cook Islands", "UK citizen")
    groups = {
        "Medical emergency": ("treated", "transported", "medical emergency"),
        "Accident": ("meets ACC criteria", "within 24 hours", "covered by ACC"),
        "Visiting from overseas": ("visiting", "cost"),
    }
    if [checked(v) for v in parts[::2]] != list(groups):
        raise ValueError("Changed charge sections")
    # The final table is a regional exception, not another visitor fee.
    final, region, tail = parts[-1].rsplit("</table>", 2)
    if clean(tail) or region.count("<table") != 1:
        raise ValueError("Changed regional notice")
    parts[-1] = final + "</table>"
    warning = checked(region[region.index("<table"):], "do not provide emergency ambulance services in Wellington or the Wairarapa")
    notes = [warning.removesuffix(" LEARN MORE"), checked(intro.replace("</li>", " | ")).rstrip(" |")]
    exclusion, = re.findall(r"<p><em><a [^>]+>Terms, conditions, and exclusions apply.*?</p>", page, re.S)
    notes.append(checked(exclusion, "does not cover call outs that occurred in the past"))
    notes.append(notice[0])
    rows, skipped = [], []
    for group, body in zip(groups, parts[1::2]):
        context = checked(body.split("<table")[0], *groups[group])
        overseas = group == "Visiting from overseas"

        def decode(label, condition):
            if overseas and label == "Travel insurance":
                return None, None
            if label == "No charge" and not overseas:
                checked(condition, "active", "Ambulance Membership")
                if group == "Accident":
                    checked(condition, "more than 24 hours", "ACC criteria")
                kind, amount = label, None
            else:
                kind = "charge" if overseas else "part charge"
                amount, = re.findall("^" + MONEY + " " + kind + "$", label)
                if overseas:
                    checked(condition, "not eligible for publicly funded health services", "treatment", "transport")
                elif amount != rate:
                    raise ValueError("Part charge conflicts with effective date notice")
                elif group == "Accident":
                    checked(condition, "more than 24 hours", "ACC criteria")
                else:
                    checked(condition, "someone else calls")
            return kind, dict(service=group, charge=label, amount_nzd=amount, condition=condition,
                              context=context, effective_from=None if overseas or amount is None else stamp)

        collect(extract_table(body), group, ("charge",) if overseas else ("part charge", "No charge"),
                decode, rows, skipped)
    return stamp, rows, notes, skipped


def membership(page):
    questions = re.findall(r"<dt>([^<]+)</dt>\s*(<dd>.*?</dd>)", page, re.S)

    def answer(title):
        block, = [body for question, body in questions if plain(question) == plain(title)]
        return block

    section = answer("How much is the updated ambulance membership fees?")
    header, *blocks = extract_table(section)
    title, cost = pair(header)
    stamp, = re.findall("^Cost from " + DATE + r"\*$", cost)
    if title != "Membership Type" or not clean(section).startswith("From " + stamp + ","):
        raise ValueError("Changed membership fee heading or date")
    if checked(answer("When does the change come into effect?")).rstrip(".") != stamp:
        raise ValueError("Conflicting effective dates")
    notes = [checked(section.split("</table>")[-1], "Prices include GST"),
             checked(answer("Are there any exclusions?"), "Wellington and the Wairarapa", "eligible",
                     "Medical Alarm", "Non-emergent transport")]
    # Keep the household restriction and dispatch caveat with the prices.
    # The first paragraphs answer these questions without contact or triage instructions.
    for question, marker in (
        ("Can a rest-home, or business get a Household Ambulance Membership?", "independent living"),
        ("Does an Ambulance Membership guarantee me an ambulance?", "Not necessarily"),
    ):
        try:
            body = answer(question)
            first = re.search(r"<p\b[^>]*>.*?</p>", body, re.S)
            if first and not HIDDEN.search(html.unescape(body)):
                notes.append(question + " " + checked(first[0], marker))
        except ValueError:
            continue
    plans = {"Individual": "", "Joint": "2 people living permanently at the same address",
             "Household": "3+ people living permanently at the same address"}

    def decode(plan, price):
        name = plan.split()[0]
        if name not in plans or not plan.startswith(name + " Membership") or plans[name] not in plan:
            raise ValueError("Unverified plan")
        amount, = re.findall("^" + MONEY + r" p\.a\.$", price)
        return name, dict(service=plan, charge=price, amount_nzd=amount, effective_from=stamp)

    rows, skipped = [], []
    collect(blocks, "Membership", plans, decode, rows, skipped)
    return stamp, rows, notes, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("schedule", choices=URL)
    parser.add_argument("--json", action="store_true")
    url = URL["charges"]
    try:
        mode = parser.parse_args(argv).schedule
        url = URL[mode]
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1500000)
        if final != url:
            raise ValueError("Unexpected schedule redirect")
        page = raw.decode("utf-8", "replace")
        page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
        page = VisiblePage().visible(page)
        if "</html>" not in page or "<!--" in page or NEXT_LINK.search(page):
            raise ValueError("Incomplete or paginated page")
        title, = re.findall(r"<h1\b.*?</h1>", page, re.S)
        checked(title, "Ambulance charges explained" if mode == "charges" else "Ambulance Membership questions")
        stamp, rows, notes, skipped = (charges if mode == "charges" else membership)(page)
        start = datetime.strptime(stamp, "%d %B %Y").date()
        if start > datetime.now(NZ).date() or not rows:
            raise ValueError("Future schedule or no verified fees")
        meta = provenance(url, OWNER, latest_data=start.isoformat())
        basis = "Part charge only" if mode == "charges" else "Annual membership fees"
        meta.update(date_basis=basis + ". Other effective dates and page update date unknown.",
                    conditions=notes, warning=LIMIT, terms=TERMS, currency="NZD", timezone="Pacific/Auckland",
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, paging_complete=True,
                    total=len(rows) + len(skipped), returned=len(rows))
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify ambulance schedule: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print("NZD | effective", m["latest_data"], "NZ time |", m["date_basis"])
        print(m["warning"], m["terms"])
        print(*m["conditions"], sep="\n")
        print(m["returned"], "of", m["total"], "fees from one page")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], sep="\n")
        for r in data["results"]:
            print(" | ".join(filter(None, (r["service"], r.get("context"), r["charge"], r.get("condition")))))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
