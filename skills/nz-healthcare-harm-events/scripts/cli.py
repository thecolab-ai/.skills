#!/usr/bin/env python3
"""Read how many serious harm (adverse) events New Zealand health services reported in the newest published year."""
from datetime import datetime
import re
import sys

import reader as r
import empty_page
import word

HOST = "www.hqsc.govt.nz"
BASE = "https://" + HOST
INDEX = BASE + "/resources/resource-library/?programme=15&resource-type%5B%5D=78"  # the library's harm events infographics
OWNER = "Te Tāhū Hauora Health Quality & Safety Commission"
LICENCE = "HQSC copyright: may be reproduced accurately with attribution, not sold or used to promote anything. Provided without warranty of accuracy"
ARC, HNZ = "Aged residential care", "Health New Zealand | Te Whatu Ora"
SHORT = {ARC: "arc rest home homes aged care", HNZ: "health nz hnz public hospital hospitals", "New Zealand Private Surgical Hospital Association": "hospitals",
         "Pre-hospital & transfer services": "ambulance prehospital", "Primary care": "gp general practice", "Home and community support services": "home care"}
WORDS = {"falls": "fall", "pressure injury": "injuries bedsore bedsores ulcer ulcers sore sores", "medication/iv fluids": "medicine drug", "behaviour": "behavioural",
         "delayed diagnosis or treatment": "late delay", "health care associated infection": "infections healthcare", "retained item": "left inside surgery",
         "wrong consumer/site/side": "surgery patient", "complication": "complications"}
# The PDF is the designed original. The Word copy, made for accessibility, mislabels some of its numbers. These are the PDF's numbers, read on
# 30 December 2026, and they are used only while the page still links to that same PDF. They never replace a number. They only confirm or dispute it.
PDF = {"hash": "77088a1df02d6286ba7fee66c029b7a72d48099b", "year": "2024/25", "total": 3232,
       "services": {ARC: 2004, HNZ: 1071, "New Zealand Private Surgical Hospital Association": 66, "Pre-hospital & transfer services": 25, "Primary care": 22,
                    "Hospice services": 18, "Home and community support services": 14, "Telehealth": 9, "Other (≤5 per provider)": 3},
       ARC: {"Falls": 1154, "Pressure injury": 748, "Behaviour": 45, "Consumer accidents": 26, "Other (≤5 per category)": 18, "Adverse outcome": 7,
             "Health care associated infection": 6},
       HNZ: {"Behaviour": 235, "Falls": 210, "Pressure injury": 176, "Delayed diagnosis or treatment": 151, "Adverse outcome": 122, "Deterioration": 35,
             "Health care associated infection": 32, "Medication/IV fluids": 27, "Wrong consumer/site/side": 18, "Clinical process": 18, "Complication": 16,
             "Resources/organisation/management": 11, "Retained item": 7, "Other (≤5 per category)": 7, "Medical device/equipment": 6},
       "ethnicity": {ARC: {"European": 90, "Māori": 4, "Pacific Peoples": 1, "Asian": 2, "Other": 3},
                     HNZ: {"European": 67, "Māori": 17, "Pacific Peoples": 6, "Asian": 6, "Other": 3}}}
NOTE = ("Events reported to the Commission as SAC 1 (death or severe loss of function) or SAC 2 (major loss of function). They are reports, not all harm, and "
        "not findings of fault. More reports can mean better reporting. Aged residential care began reporting directly on 1 July 2024, so do not "
        "read a trend from the year before.")


def flat(text):
    return r.plain(str(text).replace("/", " ").replace("|", " "))


def editions(page):
    """Yearly summaries in the library list, newest first."""
    empty_page.whole_list(page)
    found = {}
    for link in r.html_tree(page).all("a"):
        match = re.fullmatch(r"/resources/resource-library/(20\d\d)(\d\d)-health-and-disability-sector-[a-z-]*adverse-events/", link.attrs.get("href", ""))
        if match:
            found[f"{match[1]}/{match[2]}"] = BASE + match[0]
    if not found:
        raise ValueError("No yearly harm events summary is on the library's list.")
    return sorted(found.items(), reverse=True)


def edition(year, url, meta):
    """The Word file's contents for one year, or None when the page has only a PDF."""
    tree = r.html_tree(r.fetch_page(url, HOST))
    title = tree.first("h1")
    if not title or year not in title.text():
        raise ValueError(f"The page at {url} is not the {year} summary.")
    links = [a.attrs["href"] for a in tree.all("a") if re.fullmatch(r"/assets/[\w./%-]+\.(docx|pdf)(\?hash=\w+)?", a.attrs.get("href", ""))]
    documents = {x.split("?")[0] for x in links if ".docx" in x}
    pdfs = {x for x in links if ".pdf" in x}
    if not documents:
        return None
    if len(documents) != 1:
        raise ValueError(f"The {year} page has {len(documents)} Word files where one was expected.")
    stamp = tree.first(cls="page-utilities__last-updated")
    dates = [datetime.strptime(d, "%d %b %Y").date().isoformat() for d in re.findall(r"\d{1,2} \w{3} 20\d\d", stamp.text())] if stamp else []
    meta.update(source_url=url, report=title.text(), document_url=BASE + documents.pop(), pdf_url=BASE + pdfs.pop() if len(pdfs) == 1 else None)
    if dates:
        meta.update(published=dates[0], page_updated=dates[-1])
    return word.blocks(r.fetch(meta["document_url"], HOST, most=15_000_000))


def read(parts):
    """{"services": [...], ARC: [...], HNZ: [...], "ethnicity": [...]} as (label, cells), the period, the stated totals and the summary sentences."""
    out, section, texts = {}, None, []
    for kind, block in parts:
        if kind == "text":
            texts.append(block)
            if flat(block) in (flat(ARC), flat(HNZ)):
                section = ARC if flat(block) == flat(ARC) else HNZ
            continue
        head = [r.plain(c) for c in block[0]] if block else []
        if head == ["health service", "reported harm events"]:
            name = "services"
        elif len(head) == 2 and head[0] == "category" and head[1] in ("number", "count"):
            name = section
        elif head[:1] == ["service"] and "european" in head:
            name = "ethnicity"
        else:
            continue
        if name is None or name in out:
            raise ValueError("The Word file has a repeated table or one with no heading.")
        out[name] = block
    words = " ".join(texts)
    period = re.search(r"(1 July 20\d\d) to (30 June 20\d\d)", words)
    total = re.search(r"received a total of ([\d,]+) serious harm event", words)
    if not period or not total or "services" not in out:
        raise ValueError("The Word file has no period, total or table of services.")
    says = [t for t in texts if re.match(r"We received a total|This is a |We acknowledge", t)]
    return out, tuple(r.long_date(d).isoformat() for d in period.groups()), r.number(total[1]), says


def compare(rows, checked):
    """Rows with their events, each confirmed or disputed by the PDF. A disputed number is left null with both versions shown."""
    out, bad, seen = [], [], set()
    mine = {flat(k): (k, v) for k, v in (checked or {}).items()}
    for row in rows[1:]:
        name = r.tidy(row[0]) if row else ""
        try:
            count = r.number(row[1])
            if not name or flat(name) in seen or len(row) != 2 or isinstance(count, float):
                raise ValueError("repeated row or not a count")
        except (ValueError, IndexError) as exc:
            bad.append((name, f"{row}: {exc}"))
            seen.add(flat(name))
            continue
        seen.add(flat(name))
        entry = {"name": name, "events": count, "agrees_with_pdf": None}
        if checked:
            theirs = mine.get(flat(name), (name, None))[1]
            entry["agrees_with_pdf"] = theirs == count
            if theirs != count:
                entry.update(events=None, word_file_says=count, pdf_says=theirs)
                bad.append((name, f"{name}: the Word file says {count:,} and the PDF says {'nothing' if theirs is None else format(theirs, ',')}"))
        out.append(entry)
    for key, (name, theirs) in mine.items():
        if key not in seen:
            out.append({"name": name, "events": None, "agrees_with_pdf": False, "word_file_says": None, "pdf_says": theirs})
            bad.append((name, f"{name}: missing from the Word file, and the PDF says {theirs:,}"))
    return out, bad


def match(value, names, extra, what):
    words = flat(value).split()
    found = [n for n in names if flat(n) == flat(value)] or [
        n for n in names if words and set(words) <= set((flat(n) + " " + extra.get(n, extra.get(n.lower(), ""))).split())]
    if not found:
        raise r.Invalid(f"Unknown {what} {value!r}. Choose from: {'; '.join(names)}.")
    return found


def answer(args, meta):
    what = args.command
    scope = [ARC, HNZ]
    if what != "services" and args.service:
        scope = match(args.service, scope, SHORT, "service (only these two have a breakdown)")
    listed = editions(r.fetch_page(INDEX, HOST))
    for year, url in listed[:2]:
        parts = edition(year, url, meta)
        if parts is not None:
            break
        meta["edition_warning"] = f"The {year} summary has no Word file, so this skill cannot read it. The year before is given."
    else:
        raise ValueError(f"The {listed[0][0]} summary has no Word file, so it cannot be read.")
    tables, (start, end), total, says = read(parts)
    if start[:4] != year[:4] or end[2:4] != year[-2:] or int(end[:4]) != int(start[:4]) + 1:
        raise ValueError(f"The {year} page links to a file for {start} to {end}.")
    checked = PDF if year == PDF["year"] and (meta["pdf_url"] or "").endswith("?hash=" + PDF["hash"]) else {}
    meta.update(year=year, period_start=start, period_end=end, latest_data=end, total_events=total, report_says=says, compared_with_pdf=bool(checked))
    note, rows, skipped = NOTE, [], []
    if checked and total != checked["total"]:
        raise ValueError(f"The Word file's total ({total:,}) no longer matches the PDF ({checked['total']:,}).")
    if what == "ethnicity":
        if "ethnicity" not in tables:
            raise ValueError("The Word file has no ethnicity table.")
        head = [c.strip("*") for c in tables["ethnicity"][0][1:]]
        for row in tables["ethnicity"][1:]:
            if not row:
                continue
            name = next((s for s in (ARC, HNZ) if flat(s) == flat(row[0])), None)
            if name is None or name in {x["service"] for x in rows}:
                skipped.append(f"ethnicity row {row}")
                continue
            if name not in scope:
                continue
            if len(row) != len(head) + 1:
                skipped.append(f"{name}: {len(row) - 1} percentages for {len(head)} ethnicity headings")
                continue
            for group, cell in zip(head, row[1:]):
                theirs = checked["ethnicity"][name].get(group) if checked else None
                if not re.fullmatch(r"\d{1,3}%", cell) or int(cell[:-1]) > 100 or (checked and theirs != int(cell[:-1])):
                    skipped.append(f"{name}, {group}: {cell!r}" + (f", and the PDF says {theirs}%" if checked else ""))
                    continue
                rows.append({"service": name, "ethnicity": group, "percent_of_events": int(cell[:-1]), "agrees_with_pdf": True if checked else None})
        skipped += [f"{s}: no ethnicity row" for s in scope if s not in {x["service"] for x in rows} and not skipped]
        note += " Share of reported events, rounded, not the chance of harm. Other includes Middle Eastern, Latin American and African, and unknown."
        return finish(meta, rows, skipped, note)

    sums = {}
    for name in (["services"] if what == "services" else scope):
        if name not in tables:
            skipped.append(f"{name}: no table in the Word file")
            continue
        got, bad = compare(tables[name], checked.get(name))
        names = [x["name"] for x in got] + [n for n, _ in bad if n and n not in {x["name"] for x in got}]
        asked = args.service if what == "services" else args.category
        extra = SHORT if what == "services" else WORDS
        if asked:
            sums.setdefault("names", []).extend(names)
            try:
                keep = match(asked, names, extra, "name")
            except r.Invalid:
                keep = []
        else:
            keep = names
        key = "service" if what == "services" else "category"
        rows += [{**({} if what == "services" else {"service": name}), key: x.pop("name"), **x} for x in got if x["name"] in keep]
        skipped += [("" if what == "services" else name + ", ") + text for n, text in bad if n in keep or not n]
        if not checked:  # with nothing to compare against, the table must at least add up
            whole = total if what == "services" else next((r.number(x[1]) for x in tables["services"][1:] if flat(x[0]) == flat(name)), None)
            added = sum(x["events"] or 0 for x in got)
            if added != whole:
                skipped.append(f"{name} table: its rows add to {added:,}, not the stated {whole if whole is None else format(whole, ',')}. A row is missing or wrong")
    if sums and not rows and not skipped:
        raise r.Invalid(f"No {'service' if what == 'services' else 'category'} matches {(args.service if what == 'services' else args.category)!r}. "
                        f"Choose from: {'; '.join(dict.fromkeys(sums['names']))}.")
    if any(x["agrees_with_pdf"] is False for x in rows):
        note += (" DISPUTED: where `events` is null, the Commission's Word file and PDF give different numbers for that name. Both are shown. "
                 "Do not present either as settled.")
        if all(sum(checked[x].values()) == checked["services"][x] for x in (ARC, HNZ)):
            note += " The PDF's numbers add up to the stated totals."
    if not checked:
        note += " These numbers come from the Word file alone and were not compared with the PDF, which has disagreed with it before."
    return finish(meta, rows, skipped, note)


def finish(meta, rows, skipped, note):
    if "edition_warning" in meta:
        note += " " + meta["edition_warning"]
    age = (r.nztime.now().date() - r.date.fromisoformat(meta["latest_data"])).days
    if age > 850:
        meta["stale"] = f"The newest year ended {age} days ago."
        note += " STALE: " + meta["stale"]
    return r.finish(meta, rows, skipped, note)


def parser():
    top = r.Parser(description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    for name, text in (("services", "events reported by each kind of health service"),
                       ("categories", "events by type, such as falls, for aged residential care and Health New Zealand"),
                       ("ethnicity", "share of events by ethnicity, for aged residential care and Health New Zealand")):
        sub = commands.add_parser(name, help=text, description=text)
        sub.add_argument("--service", help="words from a service name, such as 'aged care', hospice or 'Health NZ'")
        if name == "categories":
            sub.add_argument("--category", help="words from a type of event, such as falls, 'pressure injury' or infection")
        sub.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def line(row):
    if "ethnicity" in row:
        return f"{row['service']}: {row['ethnicity']} {row['percent_of_events']}% of reported events"
    name = ", ".join(row[k] for k in ("service", "category") if k in row)
    if row["events"] is None:
        shown = [f"{label} says {'nothing' if row[k] is None else format(row[k], ',')}" for k, label in (("word_file_says", "Word file"), ("pdf_says", "PDF"))]
        return f"{name}: DISPUTED ({', '.join(shown)})"
    return f"{name}: {row['events']:,} events"


def run(argv):
    return r.run(argv, parser, answer, url=INDEX, publisher=OWNER, licence=LICENCE)


def main(argv):
    return r.show(run(argv), line, "--json" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
