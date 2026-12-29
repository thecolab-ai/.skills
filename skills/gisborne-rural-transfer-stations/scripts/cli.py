#!/usr/bin/env python3
"""Read Gisborne district rural transfer station tables."""
import argparse
from collections import Counter
import unicodedata
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

# HTML rel is a space-separated list of link types.
PAGING_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))"""
    r"""|\shref\s*=\s*["']?[^"'<>?#\s]*\?(?:[^"'<>#\s]*&(?:amp;)?)?page=\d""", re.I,
)

OWNER = "Gisborne District Council"
SOURCE = "https://www.gdc.govt.nz/services/recycling-and-rubbish/transfer-stations"
CREDIT = "© Gisborne District Council. No commercial exploitation."
NOTE = ("No cash or sticker sales at stations. Published rural hours only. Opening now and sticker stock unknown. Keep holiday closures "
        "and site limits with the district sticker schedule. Extra summer hours omit the year. "
        "Check station restrictions before quoting district load categories.")
class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)



def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def table(body, *, directory=False):
    if re.search(r"rowspan|colspan|<table", body):
        raise ValueError("Merged or nested table")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if not rows or len(rows) != len(re.findall(r"<tr\b", body)) or len(rows) != body.count("</tr>"):
        raise ValueError("Incomplete table")
    result = []
    for pos, row in enumerate(rows):
        tag = "td" if pos else "th"
        cells = re.findall(fr"<{tag}\b[^>]*>(.*?)</{tag}>", row, re.S)
        # A complete station row with a missing/extra cell can be isolated.
        # Never guess column boundaries in broken markup or the load schedule.
        if (len(re.findall(r"<t[dh]\b", row)) != len(cells)
                or len(re.findall(r"</t[dh]>", row)) != len(cells)
                or (len(cells) != 3 and not (directory and pos))
                or " ".join(" ".join(map(text, cells)).split()) != text(row)):
            raise ValueError("Changed or incomplete table columns")
        result.append(cells)
    return result


def charges(raw):
    # The first load category is in the header, not the table body.
    result = []
    for values in table(raw):
        kind, limits, payment = map(text, values)
        if not kind or not limits or not payment or not re.search(r"[0-9]+kg", limits):
            raise ValueError("Incomplete load category")
        if kind == "Commercial load":
            if "arrangement" not in payment or "Waiapu" not in payment:
                raise ValueError("Incomplete commercial conditions")
        elif not re.fullmatch(r"\d+ (?:blue|pink) stickers?(?: or \d+ (?:blue|pink) stickers?)?", payment):
            raise ValueError("Changed sticker units")
        result.append(dict(load=kind, limits=limits, requirement=payment))
    names = {r["load"] for r in result}
    if (len(names) != len(result) or not {"Rubbish bag", "Bins and small load", "Medium load",
                                         "Large load", "Commercial load"} <= names):
        raise ValueError("Incomplete load schedule")
    return result


def stations(raw):
    header, *records = table(raw, directory=True)
    if list(map(text, header)) != ["Location", "Day and Hours", "Sticker Retailers"]:
        raise ValueError("Changed station columns")
    results, skipped = [], []
    places = [re.split(r"<br\s*/?>", cells[0] if cells else "") for cells in records]
    # A missing location cell shifts the hours into the first column.
    for cells, parts in zip(records, places):
        if len(cells) != 3 and (len(parts) != 2 or re.search(r"\d(?:am|pm)\b", text(parts[0]), re.I)):
            parts[0] = ""
    names = Counter(plain(text(parts[0])) for parts in places)
    for pos, (cells, parts) in enumerate(zip(records, places), 1):
        name = text(parts[0])
        if len(cells) != 3 or not plain(name) or names[plain(name)] > 1:
            skipped.append(name or f"station row {pos}")
            continue
        _, hours, outlets = cells
        lines = [text(s) for s in re.split(r"<br\s*/?>", hours) if text(s)]
        if (len(parts) != 2 or not text(parts[1]) or not text(outlets)
                or not re.search(r"\d(?:am|pm)", text(hours)) or not re.search(r"Closed .+", text(hours))
                or ("Additional hours" in text(hours) and "plus " not in text(hours))
                or ("Accepted" in text(hours) and "Not accepted" not in text(hours))):
            skipped.append(name or f"station row {pos}")
            continue
        unclear = [s for s in lines if re.search(r"\d\s+\d(?:am|pm)", s)]
        results.append(dict(station=name, address=text(parts[1]), hours_and_limits=lines,
                            sticker_retailers=text(outlets), unclear_times=unclear))
    if not results:
        raise ValueError("No verifiable stations")
    return results, skipped


def sticker_answer(page, question, *, optional=False):
    heading = f"<h5>{question}</h5>"
    if optional and heading not in page:
        return None
    match = re.search(re.escape(heading) + r"\s*<p>((?:(?!<h5>).)*?)</p>", page, re.S)
    if page.count(heading) != 1 or not match:
        raise ValueError(f"Cannot verify sticker condition: {question}")
    return text(match[1])


def parse(page, today):
    if "</html>" not in page or "\ufffd" in page or PAGING_LINK.search(page):
        raise ValueError("Incomplete or paginated directory")
    stamp, = re.findall(r'<meta name="dcterms.modified"\s+content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if modified.tzinfo is None or modified.date() > today:
        raise ValueError("Undated or future page")
    rural, = re.findall(r'<span id="rural">Rural</span> township transfer stations</h2>(.*?)'
                        r'<h2>Rural sticker prices and information</h2>', page, re.S)
    directory, loads = re.findall(r"<table\b[^>]*>(.*?)</table>", rural, re.S)
    if rural.count("<table") != 2 or "no discount for part loads" not in rural:
        raise ValueError("Changed rural fee information")
    intro, = re.findall(r"<p>(All rubbish must have a council-approved rubbish sticker[^<]+)</p>", rural)
    discount, = re.findall(r"<p>([^<]*no discount for part loads[^<]*)</p>", rural)
    prices, = re.findall(r"<h4>Rural rubbish sticker prices</h4>(.*?)</ul>", page, re.S)
    labels = [text(v) for v in re.findall("<li>(.*?)</li>", prices, re.S)]
    if ("recommended retail price" not in prices or len(labels) != 2
            or not all(re.fullmatch(fr"{colour} sticker: \$[0-9]+\.[0-9]{{2}}", value)
                       for colour, value in zip(("Blue", "Pink"), labels))):
        raise ValueError("Changed sticker prices")
    answers = [sticker_answer(page, f"Can I {action} at a transfer station?")
               for action in ("pay cash", "buy stickers")]
    if not all(s.startswith("No.") for s in answers):
        raise ValueError("Changed cash or sticker outlet rules")
    missing = []
    for question in ("Can I use half a sticker for half a load?", "Can anyone use a rural transfer station?"):
        answer = sticker_answer(page, question, optional=True)
        if answer is None:
            missing.append(question)
            continue
        # Keep the council's direct answer and qualification, omitting further suggestions.
        sentences = re.split(r"(?<=\.)\s+", answer)
        if len(sentences) < 2 or sentences[0] not in ("Yes.", "No."):
            raise ValueError("Changed rural sticker conditions")
        answers.append(" ".join([question, *sentences[:2]]))
    rows, skipped = stations(directory)
    details = dict(recommended_retail_nzd=labels, load_schedule=charges(loads),
                   conditions=[text(intro), text(discount), *answers], missing_conditions=missing)
    details["notice"] = NOTE + (" Page is over a year old." if (today - modified.date()).days > 365 else "")
    if missing:
        details["notice"] += " Answers unknown for: " + " ".join(missing)
    return rows, skipped, stamp, details


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    meta = provenance(SOURCE, OWNER, licence=CREDIT)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--station", help="substring of station name")
    parser.add_argument("--retailer", help="substring of a listed sticker retailer")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.station or "")
        retailer = plain(args.retailer)
        if args.station is not None and not term:
            raise Invalid("Supply text or omit --station")
        if args.retailer is not None and not retailer:
            raise Invalid("Supply text or omit --retailer")
        page = fetch_text(SOURCE, allowed_hosts={"www.gdc.govt.nz"}, timeout=15, max_bytes=1500000)
        today = nztime.now().date()
        rows, skipped, stamp, details = parse(page, today)
        matches = [r for r in rows if term in plain(r["station"]) and retailer in plain(r["sticker_retailers"])]
        meta = provenance(SOURCE, OWNER, licence=CREDIT, latest_data=stamp)
        meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped or details["missing_conditions"]), skipped=skipped,
                    skipped_count=len(skipped), **details, timezone="Pacific/Auckland",
                    currency="NZD", local_date=today.isoformat())
        if not matches:
            if skipped:
                raise ValueError(f"No verified match. Skipped {skipped}")
            raise Invalid("No matching rural transfer station. Hours unknown.")
        return result_envelope(matches, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE, m["retrieved_at"], file=sys.stderr)
    else:
        print(CREDIT, SOURCE, "retrieved", m["retrieved_at"])
        print("{returned} of {total} stations | one page | modified {latest_data} | Pacific/Auckland".format(**m))
        print(m["notice"], "Recommended retail NZD", *m["recommended_retail_nzd"], *m["conditions"], sep="\n")
        if m["skipped_count"]:
            print("PARTIAL. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print("{station} | {address} | Sticker outlets: {sticker_retailers}".format(**row))
            print(*row["hours_and_limits"], sep="\n")
            for line in row["unclear_times"]:
                print("Unclear published time, closing time unknown:", line)
        print("District schedule subject to station restrictions")
        for load in m["load_schedule"]:
            print("{load} | {limits} | {requirement}".format(**load))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
