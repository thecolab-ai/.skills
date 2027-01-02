#!/usr/bin/env python3
"""Published fees for New Zealand registers other than the Companies Register."""
from __future__ import annotations

import re

import kit
from kit import SourceError, clean, command, matches, number, run

PUBLISHER = "New Zealand Companies Office, MBIE"
LICENCE = "CC BY 4.0, Ministry of Business, Innovation and Employment"
HOME = "https://www.companiesoffice.govt.nz/all-registers/"
PAGES = {
    "incorporated-societies": ("https://is-register.companiesoffice.govt.nz/help-centre/forms-and-fees/fees/", "incorporated societ"),
    "limited-partnerships": ("https://lp-register.companiesoffice.govt.nz/help-centre/forms-and-fees-for-limited-partnerships-nz/fees/",
                             "limited partnership"),
    "building-societies": ("https://www.companiesoffice.govt.nz/all-registers/building-societies/fees-levies/", "building societ"),
    "credit-unions": ("https://www.companiesoffice.govt.nz/all-registers/credit-unions/fees-levies/", "credit union"),
    "friendly-societies": ("https://www.companiesoffice.govt.nz/all-registers/friendly-societies/fees-levies/", "friendly societ"),
    "retirement-villages": ("https://www.companiesoffice.govt.nz/all-registers/retirement-villages/managing-your-retirement-village/fees/",
                            "retirement village"),
}
HOSTS = {"www.companiesoffice.govt.nz", "is-register.companiesoffice.govt.nz", "lp-register.companiesoffice.govt.nz"}
TOTAL = {"total excl gst": "total_excl_gst", "fee excl gst": "total_excl_gst", "total incl gst": "total_incl_gst"}
RULES = re.compile(r"no Companies Office fee|fee for such change|is able to charge|based on the number of units|collects fees on behalf", re.I)


def amount(text):
    """$ figures as numbers. 'No fee' and 'N/A' have no number."""
    if text.lower() in ("no fee", "n/a", "-", ""):
        return None
    if not text.startswith("$"):
        raise SourceError(f"not a fee: {text!r}")
    return number(text)


def section(root, table):
    """The nearest heading above a table."""
    last = ""
    for node in root.walk():
        if node is table:
            return last
        if node.tag in ("h1", "h2", "h3", "h4"):
            last = node.text()
    return last


def read(register):
    """Every fee row on one register's page."""
    url, title = PAGES[register]
    root = kit.page(url, HOSTS, pause=5)
    if not any(title in h.text().lower() for h in root.all("h1")):
        raise SourceError(f"{url} is no longer the {register} fees page")
    lines = root.lines()
    text = " ".join(lines)
    if "Fees" not in text or not root.all("table"):
        raise SourceError(f"{url} has no fee table")
    since = re.search(r"effective from (\d{1,2} [A-Z][a-z]+ 20\d\d)", text)
    updated = next((m.get("content")[:10] for m in root.all("meta") if m.get("property") == "article:modified_time"), None)
    common = {"currency": "NZD", "effective_from": kit.day(since[1]) if since else None, "page_updated": updated, "source_url": url}
    rows, odd = [], []
    for table in root.all("table"):
        cells = [[clean(c.text()) for c in row] for row in kit.grid(table)]
        head = cells[0] if cells else []
        totals = {i: TOTAL[h.lower()] for i, h in enumerate(head) if h.lower() in TOTAL}
        if "total_incl_gst" not in totals.values():
            raise SourceError(f"a fee table on {url} is headed {head}")
        for row in cells[1:]:
            try:
                if len(row) != len(head) or not row[0]:
                    raise SourceError("unexpected cells")
                values = {i: amount(v) for i, v in enumerate(row) if i}
                rows.append({"register": register, "section": section(root, table), "service": row[0],
                             **{name: values[i] for i, name in totals.items()},
                             "no_fee": row[-1].lower() == "no fee",
                             "published": {h: v for h, v in zip(head[1:], row[1:])}, **common})
            except SourceError as exc:
                odd.append(f"{register}: {' | '.join(row)} ({exc})")
    for line in lines:
        late = re.fullmatch(r"(.+ working days after the due date) [\u2013\u2014-] (\$[\d,.]+)", line)
        if late:
            rows.append({"register": register, "section": "Late fees may apply", "service": "Late filing: " + late[1],
                         "total_excl_gst": None, "total_incl_gst": None, "no_fee": False,
                         "penalty": number(late[2]), "published": {"Penalty fee the Registrar is able to charge": late[2]}, **common})
    if "penalty fees" in text and sum("penalty" in r for r in rows) < 2:
        odd.append(f"{register}: could not read both late filing penalties on the page")
    if not rows:
        raise SourceError(f"no fee could be read on {url}")
    return rows, odd, [f"{register}: {line}" for line in lines if RULES.search(line)]


def gaps(rows):
    """Unit bands as published can miss the numbers between them."""
    out = []
    ends = [r["service"] for r in rows]
    below = next((int(m[1]) for s in ends if (m := re.search(r"[Ll]ess than (\d+)", s))), None)
    middle = next(((int(m[1]), int(m[2])) for s in ends if (m := re.search(r"[Bb]etween (\d+) and (\d+)", s))), None)
    above = next((int(m[1]) for s in ends if (m := re.search(r"[Mm]ore than (\d+)", s) if "working" not in s else None)), None)
    if below and middle and above:
        missing = [*range(below, middle[0]), *range(middle[1] + 1, above + 1)]
        if missing:
            out.append(f"The published bands do not say which fee applies to exactly {' or '.join(map(str, missing))} units.")
    return out


def fees(args):
    wanted = [args.register] if args.register else list(PAGES)
    done, failed = kit.each(wanted, read)
    rows, odd, rules = [], [], []
    for _, (found, bad, said) in done:
        rows += found
        odd += bad
        rules += said
    have = rows
    if args.service:
        rows = [r for r in rows if matches(args.service, r["service"]) or matches(args.service, r["section"])
                or matches(args.service, f"{r['register']} {r['section']} {r['service']}")]
    warnings = [f"Register not read: {f}" for f in failed]
    if odd:
        warnings.append(f"{len(odd)} row(s) could not be read and are left out: {'; '.join(odd)}")
    warnings += gaps(rows)
    note = ("Figures are as published. Levies and Land Information New Zealand (LINZ) charges are separate where the source lists them."
            if rows else f"No published fee matches {args.service!r}. Services listed: "
            + "; ".join(dict.fromkeys(f"{r['register']}: {r['service']}" for r in have)))
    if not rows and (odd or failed):
        note = f"No match for {args.service!r} among readable fees. Missing entries may match."
    shown = {r["register"] for r in rows}
    dates = [r["page_updated"] for r in rows or have if r["page_updated"]]
    return rows, {"source_url": PAGES[wanted[0]][0] if len(wanted) == 1 else HOME, **({"latest_data": max(dates)} if dates else {}),
                  "partial": bool(failed or odd), "registers_read": [name for name, _ in done], "warnings": warnings,
                  "source_rules": [r for r in rules if r.split(":")[0] in shown], "note": note}


def registers(args):
    return [{"register": name, "source_url": url} for name, (url, _) in PAGES.items()], {"source_url": HOME}


def build():
    parser = kit.ArgumentParser(prog="nz-noncompany-register-fees", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = command(sub, "fees", fees, "fees for one register, or all six (about 20 seconds)")
    one.add_argument("register", nargs="?", choices=PAGES)
    one.add_argument("--service", help="words from the service, such as 'annual return'")
    command(sub, "registers", registers, "registers covered and their fee pages")
    return parser


def show(rows, meta):
    for r in rows:
        if "service" not in r:
            print(r["register"], r["source_url"])
            continue
        price = ("no fee" if r["no_fee"] else f"${r['penalty']:,} penalty, GST not stated" if "penalty" in r else
                 f"${r['total_incl_gst']:,.2f} incl GST" if r["total_incl_gst"] is not None else "not published")
        detail = ", ".join(f"{k} {v}" for k, v in r["published"].items() if v != "N/A")
        print(f"{r['register']} | {r['section']} | {r['service']}: {price} ({detail})"
              + (f", effective from {r['effective_from']}" if r["effective_from"] else ""))
    for rule in meta.get("source_rules", []):
        print("Source says:", rule)


def main(argv=None):
    return run(argv, build, show, source_url=HOME, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
