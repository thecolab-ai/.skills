#!/usr/bin/env python3
"""Membership that New Zealand unions reported in their annual returns."""
from __future__ import annotations

import re

import kit
from kit import InputError, SourceError, clean, command, matches, number, run, words

HOST = "www.companiesoffice.govt.nz"
INDEX = "https://www.companiesoffice.govt.nz/all-registers/registered-unions/annual-return-membership-reports/"
PUBLISHER = "Registrar of Unions, Companies Office, MBIE"
LICENCE = ("CC BY 4.0, Ministry of Business, Innovation and Employment (published annual reports; "
           "register contents and public notices are excluded)")
NOT_FILED = "N/R: the union had not filed its annual return for this year when the report was published"
COUNTS = "Members reported by the union at 1 March. Not the number of people covered by a collective agreement."


def fetch(url):
    return kit.page(url, {HOST}, pause=5)


def years():
    """Report years linked from the index, newest first."""
    links = {a.get("href") for a in fetch(INDEX).all("a")}
    found = sorted({int(m[1]) for link in links if (m := re.fullmatch(re.escape(INDEX) + r"(20\d\d)/?", link))}, reverse=True)
    if not found:
        raise SourceError("the report index has no yearly reports")
    return found


def pick(year):
    have = years()
    if year is None:
        return have[0]
    if year not in have:
        raise InputError(f"no {year} report: the source has {', '.join(map(str, have))}")
    return year


def report(year):
    """The three tables, footnotes and dates of one yearly report."""
    url = f"{INDEX}{year}/"
    root = fetch(url)
    main = (root.all("main") or [root])[0]
    if not any(re.search(rf"report {year}\b", h.text()) for h in main.all("h1")):
        raise SourceError(f"{url} is not the {year} report")
    tables = {}
    for table in main.all("table"):
        rows = kit.grid(table)
        head = [clean(c.text()) for c in rows[0]] if rows else []
        kind = ("unions" if head and head[0].lower() == "name of union" else
                "industry" if head and head[0].lower() == "industry" else
                "totals" if len(head) > 2 and not head[0] and all(re.fullmatch(r"20\d\d", h) for h in head[1:]) else None)
        if kind:
            if kind in tables:
                raise SourceError(f"two {kind} tables")
            tables[kind] = (head, rows[1:], table)
    updated = next((m.get("content")[:10] for m in root.all("meta") if m.get("property") == "article:modified_time"
                    or m.get("name").endswith("modified_time")), None)
    return {"url": url, "year": year, "tables": tables, "main": main, "updated": updated}


def need(rep, kind):
    if kind not in rep["tables"]:
        raise SourceError(f"the {rep['year']} report has no {kind} table")
    return rep["tables"][kind]


def footnotes(rep):
    """Numbered notes under the union table."""
    table = need(rep, "unions")[2]
    after, notes = False, []
    for node in rep["main"].walk():
        if node is table:
            after = True
        elif after and node.tag == "ol":
            notes = [li.text() for li in node.all("li")]
            break
    if not notes:
        lines = rep["main"].lines()
        notes = [m[1] for line in lines[lines.index("Footnotes") + 1:] if (m := re.match(r"\d+\.\s+(.+)", line))] \
            if "Footnotes" in lines else []
    return notes


def unions(rep):
    """Every union row, and the rows that could not be read."""
    head, rows, _ = need(rep, "unions")
    if len(head) != 2 or head[1] != f"Membership as at 1 March {rep['year']}":
        raise SourceError(f"the union table is headed {head}")
    notes, good, odd = footnotes(rep), [], []
    for row in rows:
        cells = [clean(c.text()) for c in row]
        found = re.fullmatch(r"(N/?R|-|\d+|\d{1,3}(?:,\d{3})+)\s*(?:\[\s*(\d+)\s*\]|\(\s*See footnote (\d+)\s*\))?", cells[1]) if len(cells) == 2 else None
        if not found or not cells[0]:
            odd.append(" | ".join(cells))
            continue
        mark = int(found[2] or found[3] or 0)
        record = {"union": cells[0], "members": None, "filed": None, "as_at": f"{rep['year']}-03-01",
                  "published_value": cells[1], "footnote": None}
        if mark:
            record["footnote"] = notes[mark - 1] if mark <= len(notes) else f"footnote {mark}, text not found on the page"
        if found[1][0] == "N":
            record["filed"] = False
        elif found[1] != "-":
            record.update(members=number(found[1]), filed=True)
        good.append(record)
    if not good or len(odd) > len(good) // 5:
        raise SourceError(f"{len(odd)} of {len(rows)} union rows could not be read")
    return good, odd


def report_unions(year):
    rep = report(year)
    return (rep, *unions(rep))


def initials(query, name):
    """PSA or NZNO as consecutive first letters of the name."""
    letters = "".join(w[0] for w in words(name) if w not in ("of", "the", "and", "for"))
    word = "".join(words(query))
    return len(words(query)) == 1 and 3 <= len(word) <= 6 and word in letters


def find(name, rows):
    exact = [r for r in rows if matches(name, r["union"])]
    return (exact, "name") if exact else ([r for r in rows if initials(name, r["union"])], "initials")


def extra(rep, odd=(), **more):
    warnings = [f"{len(odd)} row(s) could not be read and are left out: {'; '.join(odd)}"] if odd else []
    return {"source_url": rep["url"], "latest_data": f"{rep['year']}-03-01", "page_updated": rep["updated"],
            "partial": bool(odd), "warnings": warnings + more.pop("warnings", []), **more}


def union(args):
    if not words(args.name):
        raise InputError("give part of a union's name")
    wanted = years() if args.history else [pick(args.year)]
    out, odd, absent, newest, how = [], [], [], None, set()
    done, failed = kit.each(wanted, report_unions)
    for year, (rep, rows, bad) in done:
        newest = newest or rep
        odd += [f"{year}: {b}" for b in bad]
        found, by = find(args.name, rows)
        if found:
            how.add(by)
            out += [{**r, "source_url": rep["url"]} for r in found]
        else:
            absent.append(year)
    warnings = [f"Year not read: {f}" for f in failed]
    if out and absent:
        warnings.append(f"No matching name in {', '.join(map(str, absent))}. Unions merge and change names: "
                        "search the earlier or later name too.")
    if any(r["filed"] is False for r in out):
        warnings.append(NOT_FILED + ". It is not zero members.")
    if any(r["filed"] is None for r in out):
        warnings.append("A dash in the report is not explained by the source, so members and filing are unknown.")
    if "initials" in how:
        warnings.append("Matched on initials, not on the name: check it is the union you mean.")
    note = COUNTS if out else (f"No union name matches {args.name!r} in the readable rows of the {', '.join(str(year) for year, _ in done)} report(s). "
                               "Try a distinctive word from the full legal name.")
    fields = extra(newest, odd, warnings=warnings, note=note, years=[year for year, _ in done])
    return out, {**fields, "partial": bool(odd or failed)}


def ranked(args):
    rep = report(pick(args.year))
    rows, odd = unions(rep)
    filed = sorted((r for r in rows if r["filed"]), key=lambda r: -r["members"])
    missing = [r for r in rows if r["filed"] is False]
    unknown = [r for r in rows if r["filed"] is None]
    chosen = missing if args.not_filed else filed
    out = chosen[:args.limit]
    note = COUNTS if out else ("No readable row is marked N/R." if args.not_filed else "No membership counts were reported in the readable rows.")
    warnings = [NOT_FILED + "."] if args.not_filed else []
    if unknown:
        warnings.append(f"Shown as a dash, meaning not explained: {', '.join(r['union'] for r in unknown)}")
    return out, extra(rep, odd, total=len(chosen), truncated=len(out) < len(chosen), note=note, warnings=warnings,
                      unions_listed=len(rows), unions_filed=len(filed), unions_not_filed=len(missing))


def industry(args):
    rep = report(pick(args.year))
    head, rows, _ = need(rep, "industry")
    names = {"females": "females", "female": "females", "males": "males", "male": "males", "sub totals": "published_total",
             "another gender": "another_gender", "no gender provided": "no_gender_provided",
             "another gender or no gender provided": "another_or_no_gender"}
    keys = []
    for h in head[1:]:
        label = re.sub(r"\s*\(see note below\)", "", h.lower())
        if label not in names:
            raise SourceError(f"unknown industry column {h!r}")
        keys.append(names[label])
    out, odd = [], []
    for row in rows:
        cells = [clean(c.text()) for c in row]
        try:
            if len(cells) != len(head):
                raise SourceError("wrong number of cells")
            out.append({"industry": cells[0], **{k: number(v) for k, v in zip(keys, cells[1:])}, "as_at": f"{rep['year']}-03-01"})
        except SourceError:
            odd.append(" | ".join(cells))
    if not out:
        raise SourceError("no industry row could be read")
    if args.name:
        chosen = [r for r in out if matches(args.name, r["industry"])]
        if not chosen:
            raise InputError(f"no industry matches {args.name!r}: choose from {'; '.join(r['industry'] for r in out)}")
        out = chosen
    warnings = [] if "published_total" in keys else ["This report publishes no industry totals. Only the gender columns are shown."]
    lines = rep["main"].lines()
    if "Note" in lines:
        warnings.append("Source note: " + lines[lines.index("Note") + 1].lstrip("- "))
    return out, extra(rep, odd, warnings=warnings, note=COUNTS)


def totals(args):
    rep = report(pick(args.year))
    head, rows, _ = need(rep, "totals")
    out = []
    for i, year in enumerate(head[1:], 1):
        out.append({"as_at": f"{year}-03-01", "measures": {clean(r[0].text()): clean(r[i].text()) for r in rows}})
        if "Number of union members at 1 March" not in out[-1]["measures"]:
            raise SourceError("the trends table has no membership row")
    summary = [line for line in rep["main"].lines() if line.startswith("Based on the returns received")]
    return out, extra(rep, note=COUNTS, report_summary=summary[0] if summary else None, warnings=[
        "Percentages are shown as published. The report's text and its trends table can give different percentages "
        "for the same year: quote which one you used."])


def listed(args):
    return [{"year": y, "as_at": f"{y}-03-01", "source_url": f"{INDEX}{y}/"} for y in years()], {"source_url": INDEX}


def build():
    parser = kit.ArgumentParser(prog="nz-union-membership", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = command(sub, "union", union, "members a union reported, and whether it filed")
    one.add_argument("name", help="part of the union's name, or its initials")
    when = one.add_mutually_exclusive_group()
    when.add_argument("--year", type=int, help="report year (default: the latest)")
    when.add_argument("--history", action="store_true", help="every report year, about 40 seconds")
    many = command(sub, "list", ranked, "unions by reported members, largest first")
    many.add_argument("--year", type=int)
    many.add_argument("--not-filed", action="store_true", help="only unions with no return for the year")
    many.add_argument("--limit", type=kit.limit, default=20)
    trade = command(sub, "industry", industry, "members by industry and gender")
    trade.add_argument("name", nargs="?", help="part of an industry's name")
    trade.add_argument("--year", type=int)
    command(sub, "totals", totals, "national membership and density, five years").add_argument("--year", type=int)
    command(sub, "years", listed, "report years available")
    return parser


def show(rows, meta):
    for r in rows:
        if "union" in r:
            count = (f"{r['members']:,} members" if r["filed"] else
                     "no return filed (N/R)" if r["filed"] is False else f"unknown (shown as {r['published_value']})")
            print(f"{r['as_at']}  {r['union']}: {count}" + (f" [{r['footnote']}]" if r["footnote"] else ""))
        elif "industry" in r:
            print(f"{r['industry']}: " + ", ".join(f"{k.replace('_', ' ')} {v:,}" for k, v in r.items() if k not in ("industry", "as_at")))
        elif "measures" in r:
            print(r["as_at"] + ": " + "; ".join(f"{k} {v}" for k, v in r["measures"].items()))
        else:
            print(r["year"], r["source_url"])
    if meta.get("truncated"):
        print(f"Showing {len(rows)} of {meta['total']}. Use --limit for more.")
    if meta.get("report_summary"):
        print("Report text:", meta["report_summary"])


def main(argv=None):
    return run(argv, build, show, source_url=INDEX, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
