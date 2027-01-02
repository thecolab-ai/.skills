"""Read dated tables of amounts from MAP: the current one, and the older ones its page links to."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
import math
import re
import sys

import mapguide
from kit import Changed, InputError, failure
from mapguide import nzfetch, plain

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime  # noqa: E402

DAY = re.compile(r"\b(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})\b")
MONEY = re.compile(r"\$ ?((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)(?![\d,]|\.\d|\s*[-–—]?\s*\d)")
LABELS = {"category", "allowance", "family circumstances", "initial stand down"}
OTHER_PAGES = re.compile(r"(previous|current|historical) (rates|amounts|thresholds|limits)$")


def today():
    return nztime.now().date()


def days(text):
    found = []
    for day, month, year in DAY.findall(text):
        found.append(datetime.strptime(f"{day} {month} {year}", "%d %B %Y").date())
    return found


def ask_date(value):
    try:
        wanted = date.fromisoformat(value)
    except ValueError:
        raise InputError("give --on as YYYY-MM-DD") from None
    if wanted > today():
        raise InputError("--on is in the future. The manual only has tables that apply now or earlier.")
    return wanted


def period(cell, *texts):
    """How often an amount applies: what its own cell says, else the nearest heading that says so."""
    if re.search(r"\bannual\b|\bper year\b", cell):
        return "per year"
    for text in texts:
        weeks = re.search(r"\b(26|52|104)[- ]week", text)
        if weeks:
            return f"in a {weeks[1]}-week period"
        for pattern, name in ((r"\bannual\b|\bper year\b|\beach year\b", "per year"), (r"\bprevious 5 years\b", "over the previous 5 years"),
                              (r"\bdaily\b", "per day"), (r"\bweekly\b|\bper week\b", "per week")):
            if re.search(pattern, text, re.I):
                return name
    return None


def amount(text):
    """The figure, only when the cell holds exactly one and starts with it. Otherwise the words must be read."""
    found = MONEY.match(text)
    if found and text.count("$") == 1:
        number = float(found[1].replace(",", ""))
        return number if math.isfinite(number) else None
    return None


def read_rows(table, heading, intro, unread):
    """One record per table row: what it is for, and each published amount with its column heading."""
    head, body = table[0], table[1:]
    if not body or not any(len(row) == len(head) for row in body):
        raise Changed("a table has rows that do not line up with its headings")
    names = [plain(h) for h in head]
    labels = 0
    while labels < len(head) and names[labels] in LABELS:
        labels += 1
    if not labels and not any("$" in row[0] for row in body):
        labels = 1
    if labels == len(head):
        raise Changed("a table has no amount column")
    rows = []
    for index, row in enumerate(body, 1):
        if len(row) != len(head):
            unread.append(f"{heading or head[-1]}, row {index}: columns do not line up")
            continue
        parts = []
        for cell in row[:labels]:
            if cell and cell not in parts and not (cell.startswith("$") and cell in row[labels:]):
                parts.append(cell)
        amounts, status = [], None
        for name, title, cell in zip(names[labels:], head[labels:], row[labels:]):
            if name == "status":
                status = cell or None
            elif cell and period(cell) and row[labels:].count(cell) > 1:  # a yearly sum repeated under weekly headings
                if not amounts:
                    amounts.append({"measure": "same in every column", "published": cell, "nzd": amount(cell), "period": period(cell)})
            elif cell:
                amounts.append({"measure": title, "published": cell, "nzd": amount(cell), "period": period(cell, title, heading, intro)})
        record = {"category": parts[0] if parts else None, "detail": " > ".join(parts[1:]) or None, "amounts": amounts}
        if "status" in names:
            record["status"] = status
        if not amounts:
            unread.append(f"{heading or head[-1]}, row {index}: no amounts")
            continue
        rows.append(record)
    if not rows:
        raise Changed("no readable rows of amounts")
    return rows


def schedule(key, page, effective, current):
    """The page as a record: its own wording, then each table under its heading."""
    groups, notes, unread = [], [], []
    for section in page["sections"]:
        if OTHER_PAGES.search(plain(section["heading"])):
            continue
        intro = " ".join(line for line in section["lines"] if not line.strip().startswith("[table"))
        words = [line for line in section["lines"] if not line.strip().startswith("[table")]
        heading = section["heading"] if section["level"] > 1 else ""
        if not (heading and section["tables"]):  # wording above one table under a heading stays with that table
            notes += words
        for table in section["tables"]:
            try:
                groups.append({"heading": heading or None, "notes": words if heading else [], "rows": read_rows(table, heading, intro, unread)})
            except (Changed, IndexError) as exc:
                unread.append(f"{heading or page['title']}: {exc}")
    if not groups:
        raise Changed("no readable table of amounts" + (f" ({'; '.join(unread)})" if unread else ""))
    return {"table": key, "title": page["title"], "effective_from": effective.isoformat() if effective else None,
            "is_current_page": current, "page_modified": page["page_modified"], "url": page["url"],
            "conditions": notes, "groups": groups, "unread_tables": unread}


def stated_day(page):
    """The day the page's opening text says its amounts apply from."""
    found = days(" ".join(page["sections"][0]["lines"]))
    return found[0] if found else None


def history(page, folder):
    """Older tables the current page links to, newest first. Its own list is fuller than the chapter contents."""
    found = {}
    for section in page["sections"]:
        for link in section["links"]:
            if link["text"].startswith("At ") and link["url"].startswith(folder):
                when = days(link["text"])
                if not when:
                    raise Changed(f"unreadable historical date: {link['text']}")
                found.setdefault(when[0], link["url"])
    return sorted(found.items(), reverse=True)


def pick(key, address, folder, wanted=None):
    """The table that applied on a day (today by default) and the days of the others."""
    page = mapguide.page(address)
    first = stated_day(page)
    aim = wanted or today()
    if first and first <= aim:
        return schedule(key, page, first, True), []
    older = history(page, folder)
    if first is None and older:
        raise Changed(f"the current {key} page does not say when it applies from")
    others = [d.isoformat() for d, _ in older]
    if first is None:
        if wanted:
            raise InputError(f"the {key} table has no date in the manual, so --on cannot be used with it")
        return schedule(key, page, None, True), others
    for when, url in older:
        if when <= aim:
            old = mapguide.page(url)
            if when not in days(old["title"] + " " + " ".join(old["sections"][0]["lines"])):
                raise Changed(f"the link for {when} leads to a page for another date: {url}")
            return schedule(key, old, when, False), others
    oldest = older[-1][0] if older else first
    raise InputError(f"the manual's {key} tables only go back to {oldest}")


def narrow(record, words):
    """Keep the rows whose category or heading holds every word. None if there are none."""
    wanted = plain(words).split()
    groups = []
    for group in record["groups"]:
        rows = [r for r in group["rows"]
                if all(any(have.startswith(w) for have in plain(" ".join(filter(None, (group["heading"], r["category"], r["detail"])))).split()) for w in wanted)]
        if rows:
            groups.append({**group, "rows": rows})
    return {**record, "groups": groups} if groups else None


def categories(record):
    seen = []
    for group in record["groups"]:
        for row in group["rows"]:
            if row["category"] and row["category"] not in seen:
                seen.append(row["category"])
    return seen


def answer(args, tables, folder, index):
    """The `get` command: one table, or all of them, for a day and optional words."""
    wanted = ask_date(args.on) if args.on else None
    if args.match is not None and not plain(args.match):
        raise InputError("give a word to look for")
    keys = list(tables) if args.table == "all" else [args.table]
    results, failed, errors, seen, skipped, unread = [], [], [], [], [], []
    for key in keys:
        try:
            record, _ = pick(key, folder + tables[key][0], folder, wanted)
        except InputError as exc:
            if len(keys) == 1:
                raise
            skipped.append(str(exc))
            continue
        except (nzfetch.FetchError, ValueError) as exc:
            errors.append(exc)
            failed.append({"table": key, "url": folder + tables[key][0], "reason": failure(exc)[1]})
            continue
        seen += [c for c in categories(record) if c not in seen]
        unread += [f"{key}: {u}" for u in record["unread_tables"]]
        if args.match:
            record = narrow(record, args.match)
        if record:
            results.append(record)
    if not results and errors:
        raise errors[0]
    if not results and unread:
        raise Changed(f"no match for {args.match!r} in the parts that could be read. Unreadable: " + "; ".join(unread))
    if not results and not seen and args.match:
        raise InputError(f"the {args.table} table has no categories to match, so leave out --match")
    if not results:
        raise InputError(f"nothing in the {args.table} table{'s' if len(keys) > 1 else ''} matches {args.match!r}. Listed: " + "; ".join(seen)
                         if seen else "; ".join(skipped))
    dates = [r["effective_from"] for r in results if r["effective_from"]]
    meta = {"source_url": results[0]["url"] if len(keys) == 1 else index, "applies_on": (wanted or today()).isoformat(),
            "currency": "NZD", "partial": bool(failed or unread or skipped), "failed": failed,
            "warnings": ["Published amounts only, not a decision about what one person can get."] + skipped}
    if dates:
        meta["latest_data"] = max(dates)
        meta["latest_data_meaning"] = "the newest day one of these tables applied from; each result has its own effective_from"
    if failed:
        meta["warnings"].append("PARTIAL: could not read " + "; ".join(f"{f['table']} ({f['reason']})" for f in failed))
    if unread:
        meta["warnings"].append("PARTIAL: unreadable parts: " + "; ".join(unread))
    if any(a["nzd"] is None for r in results for g in r["groups"] for row in g["rows"] for a in row["amounts"]):
        meta["warnings"].append("Where nzd is null the source gives words or several figures. Quote the published text.")
    return results, meta


def dates(args, tables, folder):
    """The `history` command: every day a table changed."""
    page = mapguide.page(folder + tables[args.table][0])
    first, older = stated_day(page), history(page, folder)
    rows = [{"table": args.table, "effective_from": first.isoformat() if first else None, "is_current_page": True, "url": page["url"]}]
    rows += [{"table": args.table, "effective_from": d.isoformat(), "is_current_page": False, "url": u} for d, u in older]
    meta = {"source_url": page["url"], "warnings": []}
    if first:
        meta["latest_data"] = first.isoformat()
        meta["latest_data_meaning"] = "the day the current table applied from"
    return rows, meta


def show(payload):
    for row in payload["results"]:
        if "about" in row:
            print(f"{row['table']}: {row['about']}")
        elif "groups" not in row:
            print(row["effective_from"] or "undated", "(current)" if row["is_current_page"] else "", row["url"])
        else:
            print(f"\n{row['title']} [{row['table']}]\nApplies from: {row['effective_from'] or 'not stated'}"
                  f"  Page last changed: {row['page_modified'] or 'not stated'}\n{row['url']}")
            for group in row["groups"]:
                if group["heading"]:
                    print(f"\n  {group['heading']}")
                for line in group["notes"]:
                    print("  " + line)
                for line in group["rows"]:
                    name = " > ".join(p for p in (line["category"], line["detail"]) if p)
                    if name:
                        print(f"  {name}" + (f" ({line['status']})" if line.get("status") else ""))
                    for item in line["amounts"]:
                        print(f"    {item['published']}  [{item['measure']}]")
            print("\n  As published:")
            for line in row["conditions"]:
                print("  " + line)
