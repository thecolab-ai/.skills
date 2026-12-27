#!/usr/bin/env python3
"""Read the fixed-term Farmside rural wireless plan cards."""
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

URL = "https://farmside.co.nz/broadband/rural-wireless-plans/"
TERMS = "https://farmside.co.nz/standard-terms/"
NOTICE = ("NZD plan card prices. Promotions unverified. Effective date and availability unknown. Sufficient 4G coverage and capacity required. "
          "Traffic management and fair usage apply, including to free calls. Early disconnection and "
          "installation charges may apply. Voice including 111 may fail without backup power.")
MONEY = r"[1-9][0-9]*(?:\.[0-9]{2})?"
UNRELIABLE = re.compile(r"<(?:del|s|strike|template|script)\b|<!--|\bhidden\b|line-through|display\s*:\s*none|visibility\s*:\s*collapse|\bd-none\b", re.I)


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def read_plan(card, name, months, overage):
    require(not UNRELIABLE.search(card) and card.count('href="#RBIWirelessTerms"') == 1, "Check plan visibility")
    heading = re.fullmatch(r"RBI (?:Wireless Broadband(?: & Phone)? [1-9]\d*GB|Unlimited Standard(?: and Phone)?)", name)
    price, = re.findall(r"<h4>(.*?)</h4>", card, re.S)
    rate = re.fullmatch(rf"\$({MONEY}) / month", text(price))
    require(heading and rate, "Check plan and monthly price")
    features = [text(s) for s in re.findall(r'<span class="feature-text">(.*?)</span>', card, re.S)]
    require(len(features) >= 2 and len(features) == card.count('class="feature-item"'), "Missing features")
    data = re.fullmatch(r"(Unlimited|[1-9]\d*GB) anytime data( with phone line included)? "
                        r"delivered over the 4G Wireless network( Fair Use policy applies)?", features[0])
    modem = re.fullmatch(rf"{months} Months term with free 4G capable modem included "
                         rf"\(\$({MONEY}) postage fee applies\)", features[1])
    require(data and modem and data[1] in name.split(), "Plan terms disagree")
    phone = "Phone" in name
    unlimited = data[1] == "Unlimited"
    calls = "Free national & local calling, talkpacks available"
    require(bool(data[3]) == unlimited and (not data[2] or phone)
            and features.count(calls) == int(phone), "Check data and calling terms")
    return dict(plan=name, monthly_nzd=rate[1], anytime_data=data[1], term_months=int(months),
                phone=phone, calling=calls if phone else None, modem="Free 4G capable modem included",
                postage_nzd=modem[1], cap_overage_nzd_per_gb=None if unlimited else overage)


class PlanGrid(HTMLParser):
    """Bound each card by its own div and track withdrawals on enclosing elements."""

    def __init__(self, source):
        super().__init__()
        self.source = source
        self.offsets = [0] + [m.end() for m in re.finditer("\n", source)]
        self.stack = []
        self.cards = []
        self.skipped = []
        self.pending_heading = False

    def source_index(self):
        line, col = self.getpos()
        return self.offsets[line - 1] + col

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "img", "input", "hr", "source", "wbr"):
            return
        classes = (dict(attrs).get("class") or "").split()
        card = tag == "div" and "plan-item" in classes
        hidden = bool(UNRELIABLE.search(self.get_starttag_text()) or (self.stack and self.stack[-1][1]))
        outside = not any(start is not None for _, _, start, _ in self.stack)
        heading = None
        if card:
            self.pending_heading = False
        elif outside and not hidden:
            # A new template may rename both wrappers but keep the title or terms link.
            if tag in ("h2", "h3", "h4"):
                heading = self.source_index()
            elif tag == "a" and dict(attrs).get("href") == "#RBIWirelessTerms":
                if not self.pending_heading:
                    self.skipped.append("Unrecognised plan with RBI terms link")
                self.pending_heading = False
        self.stack.append((tag, hidden, self.source_index() if card else None, heading))

    def handle_endtag(self, tag):
        # A broken heading should not swallow the closing div of an otherwise separate card.
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                break
        else:
            return
        _, hidden, start, heading = self.stack[index]
        del self.stack[index:]
        if heading is not None:
            title = text(self.source[heading:self.source_index()])
            if title.startswith("RBI ") and title != "RBI Wireless Broadband Plans":
                self.skipped.append(title)
                self.pending_heading = True
        if start is not None:
            self.cards.append((self.source[start:self.source_index()], hidden))

    def handle_comment(self, data):
        if "plan-item" in data:
            # Account for archived cards, without ever quoting their prices.
            archived = PlanGrid(data)
            self.cards.extend((card, True) for card, _ in archived.read())

    def read(self):
        self.feed(self.source)
        self.close()
        require(self.cards and all(start is None for _, _, start, _ in self.stack), "Check plan boundaries")
        return self.cards


def parse(page):
    start = "<h2>RBI Wireless Broadband Plans</h2>"
    end = "<h3>Important Things to Know</h3>"
    require(page.count(start) == page.count(end) == 1 and "</html>" in page
            and not re.search("load more|pagination", page, re.I), "Missing or paged plan grid")
    # The publisher leaves this outer wrapper open at the end of the body.
    if "<div#page> not closed before </body> in <body>" in empty_page.read(page).faults:
        page = page.replace("</body>", "</div></body>", 1)
    empty_page.whole_list(page)
    grid, _, after = page.partition(end)
    before, _, body = grid.partition(start)
    require(body, "Missing plan grid")
    grid = before.rpartition("</section>")[2] + start + body
    terms = after.split('id="RBIWirelessTerms"')
    require(len(terms) == 2, "Missing rural terms")
    # The common conditions follow the sign-up section, before the separate booster terms.
    prefix = terms[0].rpartition("</section>")[2]
    notes, closing, _ = terms[1].partition("</ul>")
    require(closing and "<ul>" in notes and not UNRELIABLE.search(prefix + notes),
            "Check rural terms visibility")
    months, = re.findall(r"<li>A ([1-9]\d*) month service term applies\. Early Disconnections apply\.", notes)
    overage, = re.findall(rf"<li>Plan prices exclude data cap overages of \$({MONEY}) per GB\.</li>", notes)
    returns, = re.findall(r"<li>(Modem must be returned if the plan is terminated in the first [1-9]\d* months\.)</li>", notes)
    require("Sufficient 4G coverage and capacity is also required. Traffic management and fair usage apply." in notes
            and "Fair usage applies to Free National and Local calling." in notes
            and "emergency calls to 111), may stop working unless there is battery backup" in notes,
            "Check coverage or phone terms")
    parser = PlanGrid(grid)
    cards = parser.read()
    rows, skipped = [], parser.skipped
    for pos, (card, hidden) in enumerate(cards, 1):
        titles = re.findall(r"<h3>(.*?)</h3>", card, re.S)
        name = text(titles[0]) if len(titles) == 1 else ""
        if name == "Data boosters" and 'href="/booster-terms/"' in card:
            continue
        try:
            require(not hidden, "Withdrawn plan")
            rows.append(read_plan(card, name, months, overage))
        except ValueError:
            skipped.append(name or f"Card {pos}")
    counts = Counter(r["plan"] for r in rows)
    skipped.extend(r["plan"] for r in rows if counts[r["plan"]] > 1)
    return [r for r in rows if counts[r["plan"]] == 1], skipped, returns


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--phone", choices=("yes", "no"))
    parser.add_argument("--json", action="store_true", help="JSON is the default output")
    meta = provenance(URL, "Farmside", licence="Farmside. No open licence verified.")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"farmside.co.nz"}, timeout=15, max_bytes=600000, same_page=True)
        meta.update(provenance(URL, "Farmside"))
        rows, skipped, returns = parse(page)
        selected = [r for r in rows if not args.phone or r["phone"] == (args.phone == "yes")]
        meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    latest_data=None, notice=NOTICE, standard_terms_url=TERMS, modem_return=returns,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        require(rows and (selected or not skipped), "No verifiable plans for request")
        if not selected:
            raise InputError("No matching plan")
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Farmside plans. {exc}", meta)


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
