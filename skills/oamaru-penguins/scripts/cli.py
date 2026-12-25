#!/usr/bin/env python3
"""Read evening viewing figures and tickets from Ōamaru Penguins."""
import argparse
from datetime import datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Ōamaru Penguins"
HOST = "www.penguins.co.nz"
HOME = "https://" + HOST + "/"
VIEW = HOME + "visit/evening-viewing/"
TERMS = HOME + "about/terms-and-conditions/"
LABELS = ("Adult", "Seniors, students, BBH, Top 10, YHA", "Children (5-17)",
          "Family Pass (2 Adults + 2 Children)", "Children under 5 are free")
HIDDEN = re.compile(r"<(?:s|strike|del|script|template|style|noscript)\b|line-through|\bhidden\b|"
                    r"display\s*:\s*none|visibility\s*:\s*collapse|opacity\s*:\s*0\b", re.I)


def require(ok):
    if not ok:
        raise ValueError("Changed source")


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, same_page=True)
    require(page.count("</html>") == 1 and not re.search(r"""rel\s*=\s*['"]?next""", page, re.I))
    require(re.findall(r'<link rel="canonical" href="([^"]+)"', page) == [url])
    empty_page.whole_list(page)
    return re.sub(r"<(svg)\b.*?</\1>", "", page, flags=re.S | re.I)


def paragraphs(page):
    blocks = re.findall(r"<p\b[^>]*>.*?</p>", page, re.S)
    return "\n".join(clean(p) for p in blocks if not HIDDEN.search(unescape(p)))


def conditions(terms, viewing):
    text = paragraphs(terms)
    require("All ticket prices are in New Zealand dollars and include GST" in text
            and "valid ticket dated for that day" in text
            and "Photography or Filming is not permitted during evening viewing" in text)
    age, = re.findall(r"Children must be always supervised by a responsible adult aged (\d+) years or over", text)
    doors, = re.findall(r"doors open approximately (\d+) minutes before the start time", text)
    visit = paragraphs(viewing)
    duration, = re.findall(r"Allow (\d+-\d+ hours) for the experience", visit)
    require("Bookings are essential for premium." in visit and "cameras and filming devices are not allowed" in visit
            and "electronic devices with bright screen lighting" in visit)
    return dict(duration=duration, doors_open_approximately_minutes_before=int(doors),
                ticket="Dated for day of entry. Premium bookings essential.",
                banner="Bookings essential" if "Bookings essential: Our evening viewing" in visit else "unknown",
                supervision=f"Children always with a responsible adult aged {age}+",
                restrictions="No photography, filming, cameras or bright-screen devices during evening viewing.")


def read_prices(page, stand, skipped):
    sections = re.split(r"(?=<h2\b)", page)
    try:
        section, = [s for s in sections if s.startswith("<h2") and
                    clean(s.split("</h2>")[0]) == stand + " viewing"]
        heading, end, _ = section.partition("</h2>")
        require(end and not HIDDEN.search(unescape(heading)))
        (opening, body), = re.findall(r"(<table\b[^>]*>\s*<tbody\b[^>]*>)(.*?)</tbody>\s*</table>", section, re.S)
        require(section.count("<table") == 1 and not HIDDEN.search(opening))
        rows = re.findall(r"<tr\b.*?</tr>", body, re.S)
        require(rows and len(rows) == body.count("<tr") == body.count("</tr>"))
    except ValueError:
        skipped.append(stand + " table")
        return {}
    cells = [re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S) for row in rows]
    labels = [clean(pair[0]) if pair else "" for pair in cells]
    prices = {}
    for i, (row, pair, label) in enumerate(zip(rows, cells, labels), 1):
        amount = clean(pair[1]) if len(pair) == 2 else None
        free = label == LABELS[-1]
        if (label not in LABELS or labels.count(label) != 1 or amount is None or
                HIDDEN.search(unescape(row)) or row.count("<td") != 2 or "<th" in row or
                any("<" in cell for cell in pair) or
                (amount != "" if free else not re.fullmatch(r"\$[1-9]\d*\.\d\d", amount))):
            skipped.append(f"{stand} row {i} ({label if label in LABELS else 'unknown'})")
        else:
            prices[label] = "0.00" if free else amount[1:]
    skipped.extend(f"{stand} missing {label}" for label in LABELS if label not in labels)
    return prices


def statistic(page, tag, label):
    values = re.findall(fr"(<{tag}\b[^>]*>\s*([^<>]+?)\s*</{tag}>\s*<{tag}\b[^>]*>\s*"
                        fr"{label}\s*</{tag}>)", page)
    if len(values) == 1 and not HIDDEN.search(values[0][0]):
        return values[0][1].strip()


def statistics(home, viewing, skipped):
    stamps = re.findall(r'Updated:\s*<astro-island [^>]+?"isoDate":\[0,"([^"]+)"\]', unescape(home))
    stamp = stamps[0] if len(stamps) == 1 and "Latest Stats" in home else ""
    try:
        require(stamp.endswith("Z"))
        updated = datetime.fromisoformat(stamp[:-1] + "+00:00")
        age = (datetime.now(timezone.utc) - updated).total_seconds()
    except ValueError:
        age, stamp = -1, None
    stats = {}
    for key, label, pattern in (
            ("start_local", "Evening Viewing start time", r"(?:[1-9]|1[012]):[0-5]\dpm"),
            ("last_night_ashore", "Number of penguins arrived ashore last night", r"\d{1,5}")):
        value = statistic(home, "span", label)
        if not 0 <= age <= 86400 or not re.fullmatch(pattern, value or "") or value != statistic(viewing, "p", label):
            skipped.append(label + " (stale, inconsistent or unverified)")
            stats[key] = None
        else:
            stats[key] = int(value) if value.isdigit() else value
    return stamp, stats


def lookup(args):
    if args not in ([], ["--json"]):
        return error_envelope(2, "Expected only optional --json", provenance(VIEW, OWNER))
    url = TERMS
    try:
        terms = fetch(url)
        url = VIEW
        viewing = fetch(url)
        rules = conditions(terms, viewing)
        require(viewing.count("<table") <= 2)
        url = HOME
        home = fetch(url)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Unverified page, entry terms or price layout", provenance(url, OWNER))
    skipped = []
    stamp, stats = statistics(home, viewing, skipped)
    prices = {stand: read_prices(viewing, stand, skipped) for stand in ("General", "Premium")}
    count = sum(map(len, prices.values()))
    if not count and all(value is None for value in stats.values()):
        return error_envelope(6, "No verified figures or prices", provenance(VIEW, OWNER))
    meta = provenance(VIEW, OWNER, latest_data=stamp)
    meta.update(terms_url=TERMS, stats_url=HOME, timezone="Pacific/Auckland", currency="NZD",
                gst_included=True, prices_returned=count, total=1, returned=1, paging_complete=True,
                partial=bool(skipped), skipped=skipped, price_and_terms_dates=None,
                limits="Update applies only to stats. Start and 'last night' are site labels at that update. "
                       "Exact dates, wildlife arrivals, availability and price validity unknown.")
    return result_envelope([dict(**stats, **rules, prices_nzd=prices)], meta)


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
        print(OWNER, "| Pacific/Auckland | 1 evening experience, no paging | retrieved", m["retrieved_at"])
        print(VIEW, TERMS, HOME, sep="\n")
        print("Stats updated", m.get("latest_data", "unknown"), "| Prices and terms undated")
        print(m["limits"])
        if m["partial"]:
            print("Partial. Unknown or skipped", ", ".join(m["skipped"]))
        for key, value in data["results"][0].items():
            if key == "prices_nzd":
                print(m["prices_returned"], "ticket categories | NZD including GST")
                for stand, fares in value.items():
                    for ticket, price in fares.items():
                        print(stand, ticket, price, sep=" | ")
            else:
                print(key.replace("_", " ").capitalize(), "unknown" if value is None else value, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
