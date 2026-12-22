"""Read rate tables and holiday dates from Employment New Zealand and Inland Revenue pages.

Every parser raises ValueError when the page no longer has the shape it expects.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from html.parser import HTMLParser

MONTHS = {name: number for number, name in enumerate(
    "january february march april may june july august september october november december".split(), 1)}
WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
DAY_MONTH = re.compile(rf"\b({'|'.join(WEEKDAYS)})\s+(\d{{1,2}})\s+({'|'.join(m[:3] for m in MONTHS)})[a-z]*\b", re.I)
FULL_DATE = re.compile(rf"(\d{{1,2}})\s+({'|'.join(MONTHS)})\s+(\d{{4}})", re.I)


class Page(HTMLParser):
    """Headings, paragraphs and tables in reading order: [(kind, value), ...]."""

    BLOCKS = {"h1", "h2", "h3", "h4", "h5", "p", "li", "div", "ul", "ol", "section", "main", "table"}

    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.events: list[tuple[str, object]] = []
        self.text = ""
        self.row: list[str] | None = None
        self.table: list[list[str]] | None = None
        self.hidden = 0
        self.feed(html)

    def flush(self, kind="text"):
        value = " ".join(self.text.split())
        self.text = ""
        if value:
            self.events.append((kind, value))

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "svg"}:
            self.hidden += 1
        elif tag == "v-accordion":  # Employment NZ puts some years only in this title
            self.flush()
            self.events.append(("heading", dict(attrs).get("title") or ""))
        elif self.table is None and tag in self.BLOCKS:
            self.flush()
            if tag == "table":
                self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in {"td", "th"} and self.row is not None:
            self.text = ""

    def handle_data(self, data):
        if not self.hidden:
            self.text += data

    def handle_endtag(self, tag):
        if tag in {"script", "style", "svg"}:
            self.hidden = max(0, self.hidden - 1)
        elif self.table is not None:
            if tag in {"td", "th"} and self.row is not None:
                self.row.append(" ".join(self.text.split()))
                self.text = ""
            elif tag == "tr" and self.row is not None:
                self.table.append(self.row)
                self.row = None
            elif tag == "table":
                self.events.append(("table", self.table))
                self.table, self.text = None, ""
        elif tag in self.BLOCKS:
            self.flush("heading" if tag[0] == "h" else "text")

    def tables(self):
        return [value for kind, value in self.events if kind == "table"]

    def prose(self) -> str:
        return "\n".join(str(value) for kind, value in self.events if kind != "table")


def updated(html: str) -> str | None:
    """The page's own 'last updated' date."""
    match = re.search(r"Last (?:updated|modified):(?:\s|<[^>]*>)*(\d{1,2}) (\w{3})\w* (\d{4})", html)
    if not match:
        return None
    month = next((n for name, n in MONTHS.items() if name.startswith(match[2].casefold())), None)
    return date(int(match[3]), month, int(match[1])).isoformat() if month else None


def full_date(text: str) -> date:
    match = FULL_DATE.search(text)
    if not match:
        raise ValueError(f"expected a full date, got {text!r}")
    return date(int(match[3]), MONTHS[match[2].casefold()], int(match[1]))


def money(text: str) -> float:
    value = text.replace(",", "").strip()
    if re.fullmatch(r"\$\d+(\.\d+)?", value):
        return float(value[1:])
    if re.fullmatch(r"\d+(\.\d+)? cents", value):
        return round(float(value.split()[0]) / 100, 4)
    raise ValueError(f"expected an amount of money, got {text!r}")


def percent(text: str) -> float:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)%", text.strip())
    if not match:
        raise ValueError(f"expected a percentage, got {text!r}")
    return float(match[1])


def table_with(page: Page, *headers: str) -> list[list[str]]:
    found = [t for t in page.tables() if t and [c.casefold() for c in t[0]] == [h.casefold() for h in headers]]
    if len(found) != 1:
        raise ValueError(f"expected one table headed {headers}, found {len(found)}")
    if len(found[0]) < 2 or any(len(row) != len(headers) for row in found[0]):
        raise ValueError(f"table headed {headers} changed shape")
    return found[0][1:]


def need(pattern: str, text: str, what: str) -> re.Match:
    match = re.search(pattern, text, re.I)
    if not match:
        raise ValueError(f"the page no longer states {what} in the expected words")
    return match


def tax_year_end(day: date) -> date:
    return date(day.year + (day.month > 3), 3, 31)


def pick(rows: list[dict], day: date, today: date, *, reviewed_yearly: bool) -> dict:
    """The row in force on a day, or why there is none. Never carries a rate into an unpublished year.

    A row with no published end runs to the end of the current tax year (or, for a rate reviewed
    every year, the end of the tax year it started in).
    """
    rows = sorted(rows, key=lambda row: row["effective_from"] or "")
    iso = day.isoformat()
    for index in range(len(rows) - 1, -1, -1):
        row = rows[index]
        if row["effective_from"] and iso < row["effective_from"]:
            continue
        if row["effective_to"]:
            if iso <= row["effective_to"]:
                return {"status": "published", **row}
            return missing(rows, day, index == len(rows) - 1)
        start = date.fromisoformat(row["effective_from"])
        limit = tax_year_end(start if reviewed_yearly else max(start, today))
        if day <= limit:
            return {"status": "published", **row}
        return missing(rows, day, index == len(rows) - 1)
    return {"status": "not on this page", "asked_date": iso,
            "note": f"The source page starts at {rows[0]['effective_from']}.", "earliest_on_page": rows[0]}


def missing(rows: list[dict], day: date, after_latest: bool) -> dict:
    if after_latest:
        return {"status": "not published", "asked_date": day.isoformat(),
                "note": "The source gives no rate for this date. Do not assume the latest rate continues.",
                "latest_published": rows[-1]}
    return {"status": "not on this page", "asked_date": day.isoformat(),
            "note": "The source pages have a gap at this date."}


def close(rows: list[dict]) -> list[dict]:
    """Fill each open end with the day before the next start."""
    rows = sorted(rows, key=lambda row: row["effective_from"])
    for row, following in zip(rows, rows[1:]):
        if not row["effective_to"]:
            row["effective_to"] = (date.fromisoformat(following["effective_from"]) - timedelta(days=1)).isoformat()
    return rows


# ---- minimum wage -------------------------------------------------------------------------


def minimum_wage(current_html: str, previous_html: str) -> list[dict]:
    page = Page(current_html)
    start = full_date(need(r"rates shown below are effective from (\d+ \w+ \d{4})", page.prose(), "the start date")[1])
    table = table_with(page, "Type of minimum wage", "Per hour", "8-hour-day", "40-hour week", "80-hour fortnight")
    latest = {row[0]: money(row[1]) for row in table}
    if set(latest) != {"Adult", "Starting-out", "Training"}:
        raise ValueError(f"minimum wage types changed: {sorted(latest)}")
    history = []
    for table in Page(previous_html).tables():
        if not table or table[0][:1] != ["In force from:"] or table[0][1] != "Adult" or len(table[0]) != 4:
            raise ValueError("previous minimum wage table changed shape")
        for cells in table[1:]:
            if len(cells) != 4:
                raise ValueError("previous minimum wage row changed shape")
            rates, unchanged = {}, []
            for label, cell in zip(table[0][1:], cells[1:]):
                if cell == "n/c":
                    unchanged.append(label)
                elif cell:
                    rates[label] = money(cell)
            history.append({"effective_from": full_date(cells[0]).isoformat(), "effective_to": None,
                            "rates": rates, "_unchanged": unchanged})
    if len(history) < 20:
        raise ValueError("previous minimum wage tables are missing rows")
    history.sort(key=lambda row: row["effective_from"])
    for before, row in zip(history, history[1:]):  # "n/c" means the earlier rate still applied
        for label in row["_unchanged"]:
            row["rates"][label] = before["rates"][label]
    rows = [r for r in history if r["effective_from"] < start.isoformat()]
    # A missing year between the two pages must stay a gap, not stretch the older rate.
    last = date.fromisoformat(rows[-1]["effective_from"])
    if (start - last).days > 370:
        rows[-1]["effective_to"] = tax_year_end(last).isoformat()
    rows.append({"effective_from": start.isoformat(), "effective_to": None, "rates": latest})
    for row in rows:
        row.pop("_unchanged", None)
        row["unit"] = "NZD per hour, before tax"
    return close(rows)


# ---- income tax ---------------------------------------------------------------------------


def income_tax(html: str) -> tuple[list[dict], list[dict]]:
    page, rows, heading = Page(html), [], ""
    for kind, value in page.events:
        if kind == "heading":
            heading = str(value)
        elif kind == "table" and value and value[0] == ["For each dollar of income", "Tax rate"]:
            if not heading.casefold().startswith("from "):
                raise ValueError(f"income tax table has no dated heading: {heading!r}")
            dates = [full_date(m[0]) for m in FULL_DATE.finditer(heading)]
            brackets = [bracket(cells) for cells in value[1:]]
            for low, high in zip(brackets, brackets[1:]):
                if low["to"] is None or high["from"] not in (low["to"], low["to"] + 1):
                    raise ValueError("income tax brackets have a gap or overlap")
            if len(brackets) < 3 or brackets[0]["from"] != 0 or brackets[-1]["to"] is not None:
                raise ValueError("income tax brackets are incomplete")
            rows.append({"effective_from": dates[0].isoformat(),
                         "effective_to": dates[1].isoformat() if len(dates) > 1 else None,
                         "unit": "percent of each dollar in the bracket; brackets in NZD a year", "brackets": brackets})
    if not rows:
        raise ValueError("no dated income tax table found")
    secondary = table_with(page, "Estimated annual total income from all sources",
                           "Secondary tax code for the second source of income",
                           "Secondary tax rate (before ACC levies)")
    codes = [{"total_annual_income": row[0], "code": row[1], "rate_percent": percent(row[2])} for row in secondary]
    return close(rows), codes


def bracket(cells: list[str]) -> dict:
    numbers = [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", cells[0])]
    if len(cells) != 2 or len(numbers) not in (1, 2) or (len(numbers) == 1 and "over" not in cells[0]):
        raise ValueError(f"income tax bracket changed: {cells!r}")
    return {"from": numbers[0], "to": numbers[1] if len(numbers) == 2 else None, "rate_percent": percent(cells[1])}


# ---- ACC earners' levy --------------------------------------------------------------------


def earners_levy(html: str) -> list[dict]:
    page = Page(html)
    if "include GST" not in page.prose():
        raise ValueError("the page no longer says the levy includes GST")

    def span(text):
        dates = [full_date(m[0]).isoformat() for m in FULL_DATE.finditer(text)]
        if len(dates) != 2 or dates[0] > dates[1]:
            raise ValueError(f"levy period changed: {text!r}")
        return tuple(dates)

    caps = {span(row[0]): row for row in table_with(page, "Year", "Maximum earnings", "Maximum levy payable")}
    rows = []
    for period, rate in table_with(page, "Year", "Levy rate"):
        match = need(r"^\$([\d.]+) per \$100 \(([\d.]+)%\)$", rate, "the levy rate")
        if float(match[1]) != float(match[2]):
            raise ValueError(f"levy rate disagrees with itself: {rate!r}")
        key = span(period)
        if key not in caps:
            raise ValueError(f"no maximum earnings published for {period}")
        rows.append({"effective_from": key[0], "effective_to": key[1], "rate_percent": float(match[1]),
                     "maximum_earnings": money(caps[key][1]), "maximum_levy": money(caps[key][2]),
                     "unit": "percent of earnings including GST; maximums in NZD a year"})
    return sorted(rows, key=lambda row: row["effective_from"])


# ---- KiwiSaver ----------------------------------------------------------------------------


def kiwisaver(changes: str, employee: str, employer: str, reduction: str, government: str, today: date):
    """(dated default rates, extra current settings). Rates are in sentences, so match them strictly."""
    text = Page(changes).prose()
    first = need(r"rise from (\d(?:\.\d)?)% to (\d(?:\.\d)?)% in two stages, .* on (1 April \d{4}) and some on (1 April \d{4})",
                 text, "the two-stage rise")
    middle = need(r"default rate of (\d(?:\.\d)?)%, this will automatically rise to (\d(?:\.\d)?)% for both your contribution and your employer",
                  text, "the first rise")
    final = need(r"will rise again to (\d(?:\.\d)?)% \(from (\d(?:\.\d)?)%\) for you and your employer", text, "the second rise")
    if (first[1], first[2], middle[2]) != (middle[1], final[1], final[2]):
        raise ValueError("the KiwiSaver page's rates disagree with each other")
    stages = [full_date(first[3]), full_date(first[4])]
    rows = [
        {"effective_from": f"{stages[0].year - 1}-04-01", "effective_to": None, "rate": float(first[1])},
        {"effective_from": stages[0].isoformat(), "effective_to": None, "rate": float(middle[2])},
        {"effective_from": stages[1].isoformat(), "effective_to": None, "rate": float(final[1])},
    ]
    rows = [{"effective_from": r["effective_from"], "effective_to": r["effective_to"],
             "default_employee_rate_percent": r["rate"], "minimum_employer_rate_percent": r["rate"],
             "unit": "percent of pay before tax"} for r in rows]
    rows[0]["note"] = "This rate began earlier; the source page does not say when."
    rows = close(rows)
    now = pick(rows, today, today, reviewed_yearly=False)
    own = need(r"minimum rate you can contribute is (\d(?:\.\d)?)% of your before tax pay.*?you can choose ([\d%, .or]+?)\. ",
               Page(employee).prose(), "the employee rate")
    boss = need(r"employer must contribute at least (\d(?:\.\d)?)% of your gross earnings", Page(employer).prose(),
                "the employer rate")
    if now["status"] != "published" or float(own[1]) != now["default_employee_rate_percent"] \
            or float(boss[1]) != now["minimum_employer_rate_percent"]:
        raise ValueError("Inland Revenue's KiwiSaver pages disagree about the current rate")
    cut = need(r"lower your KiwiSaver contribution rate to (\d(?:\.\d)?)% for (3 months to a year)", Page(reduction).prose(),
               "the temporary reduction")
    text = Page(government).prose()
    most = need(r"maximum government contribution is \$([\d.]+)\. To get it all you must \D*\$([\d,.]+\d) of your own money between 1 July to 30 June",
                text, "the government contribution")
    per_dollar = need(r"(\d+) cents for every dollar", text, "the government contribution per dollar")
    income = need(r"annual taxable income of \$([\d,]+) or less", text, "the income limit")
    return rows, {
        "other_employee_rates_percent": [float(n) for n in re.findall(r"(\d+)%", own[2])],
        "temporary_reduced_rate_percent": float(cut[1]),
        "temporary_reduction_length": cut[2],
        "government_contribution": {
            "maximum_nzd": float(most[1]), "own_contribution_needed_nzd": float(most[2].replace(",", "")),
            "cents_per_dollar": int(per_dollar[1]), "taxable_income_limit_nzd": int(income[1].replace(",", "")),
            "contribution_year": "1 July to 30 June"},
    }


# ---- student loans ------------------------------------------------------------------------


def student_loan(interest_html: str, repay_html: str) -> tuple[list[dict], dict]:
    rows = []
    for year, *rates in table_with(Page(interest_html), "Tax year", "Annual interest rate", "Late payment interest rate",
                                   "Reduced late payment interest rate"):
        end = int(need(r"^(20\d\d)$", year, "the tax year")[1])
        rows.append({"tax_year": end, "effective_from": f"{end - 1}-04-01", "effective_to": f"{end}-03-31",
                     "overseas_based_interest_percent": percent(rates[0]),
                     "late_payment_interest_percent": percent(rates[1]),
                     "reduced_late_payment_interest_percent": percent(rates[2]),
                     "new_zealand_based_interest": "interest-free", "unit": "percent a year"})
    if "New Zealand-based customer, you're entitled to an interest-free" not in Page(interest_html).prose().replace("’", "'"):
        raise ValueError("the page no longer says New Zealand-based loans are interest-free")
    text = Page(repay_html).prose()
    rate = need(r"is (\d+)% of every dollar you earn over the repayment threshold", text, "the repayment rate")
    year = need(r"For the (20\d\d) tax year the annual repayment threshold is \$([\d,]+)", text, "the repayment threshold")
    pays = {name: money(need(rf"(\$[\d,.]+\d) if you['’]re paid {words}", text, f"the {name} threshold")[1])
            for name, words in (("weekly", "weekly"), ("fortnightly", "fortnightly"),
                                ("four_weekly", "every 4 weeks"), ("monthly", "monthly"))}
    end = int(year[1])
    return sorted(rows, key=lambda r: r["tax_year"]), {
        "tax_year": end, "effective_from": f"{end - 1}-04-01", "effective_to": f"{end}-03-31",
        "repayment_rate_percent": float(rate[1]), "annual_threshold": int(year[2].replace(",", "")),
        "pay_period_thresholds": pays, "unit": "percent of income over the threshold; thresholds in NZD before tax"}


# ---- kilometre rates ----------------------------------------------------------------------


def kilometre_rates(html: str, income_year: str) -> list[dict]:
    page = Page(html)
    if f"{income_year} income year" not in page.prose():
        raise ValueError(f"the page is not about the {income_year} income year")
    return [{"vehicle_type": row[0], "tier_1": money(row[1]), "tier_2": money(row[2])}
            for row in table_with(page, "Vehicle type", "Tier 1 rate per km", "Tier 2 rate per km")]


# ---- public holidays ----------------------------------------------------------------------


def holiday_tables(html: str) -> dict[int, dict[str, list[list[str]]]]:
    """{year: {"national": rows, "regional": rows}}. The year is only in the heading above the tables."""
    year, output = None, {}
    for kind, value in Page(html).events:
        if kind == "heading":
            match = re.search(r"\b(20\d\d)\b", str(value))
            if match and re.search(r"public holiday|anniversary", str(value), re.I):
                year = int(match[1])
        elif kind == "table" and value and [c.casefold() for c in value[0][1:]] == ["actual date", "observed date"]:
            scope = {"holiday": "national", "province": "regional"}.get(value[0][0].casefold())
            if scope is None or year is None or scope in output.get(year, {}):
                raise ValueError("a holiday table has no year heading, or a year appears twice")
            output.setdefault(year, {})[scope] = value[1:]
    if not output or any(len(y.get("national", [])) < 10 or len(y.get("regional", [])) < 12 for y in output.values()):
        raise ValueError("holiday tables are missing or incomplete")
    return output


def holidays(tables: dict, year: int) -> list[dict]:
    return [holiday(year, scope, row) for scope, rows in tables[year].items() for row in rows]


def holiday(year: int, scope: str, row: list[str]) -> dict:
    if len(row) != 3:
        raise ValueError(f"holiday row changed shape: {row!r}")
    dates, problems = [], []
    for name, day, month in DAY_MONTH.findall(row[2]):
        number = next(n for full, n in MONTHS.items() if full.startswith(month.casefold()))
        found = date(year, number, int(day))
        dates.append(found.isoformat())
        actual = WEEKDAYS[found.weekday()].title()
        if actual != name.title():
            problems.append(f"The page says {name.title()} {int(day)} {found:%B} {year}, but that date is a {actual}.")
    if not dates:
        raise ValueError(f"holiday row has no observed date: {row!r}")
    record = {"year": year, "scope": scope, "name": row[0] if scope == "national" else f"{row[0]} Anniversary Day",
              "observed_dates": dates, "observed_text": row[2], "actual_date_text": row[1]}
    if scope == "regional":
        record["province"] = row[0]
    if len(dates) > 1:
        record["note"] = "Two dates: the first applies to people who would normally work that day, the second to everyone else."
    if problems:
        record["source_error"] = " ".join(problems)
    return record
