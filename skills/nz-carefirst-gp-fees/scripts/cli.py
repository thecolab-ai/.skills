#!/usr/bin/env python3
"""Read Carefirst's published fees, clinics, enrolment statement and after-hours advice."""
import json
import re
from datetime import datetime, timezone
from html import unescape

from source import Changed, Invalid, Parser, fetch, note_skipped, nztime, plain, run

HOSTS = ("carefirst.co.nz",)
API = "https://carefirst.co.nz/wp-json/wp/v2/"
FEES = API + "pages/2904?_fields=link,modified_gmt,status,acf.fees"
ENROL = API + "pages/13?_fields=link,modified_gmt,status,content"
AFTER = API + "pages/1508?_fields=link,modified_gmt,status,content"
PAGE_SIZE = 100
CLINICS = API + f"clinic?per_page={PAGE_SIZE}&_fields=slug,title,link,modified_gmt,acf.address,acf.phone,acf.office_hours"
PUBLISHER = "Carefirst (New Plymouth)"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
WELCOME = re.compile(r"\b(?:welcoming|accepting|taking|enrolling|welcome|accept)\b[^.]*\bnew (?:patients|enrolments)\b")
REFUSE = re.compile(r"\b(?:not|no longer|unable|cannot|closed|paused|full|except|wait(?:ing)? ?list|limited|only|until|from)\b|n't\b")


def today():
    return nztime.now().date()


def words(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", str(markup or ""))).split())


def lines(markup):
    """The text of each paragraph, heading and list item."""
    parts = re.split(r"<br\s*/?>|</?(?:p|h\d|li|ul|ol|div)\b[^>]*>", markup or "")
    return [re.sub(r" ([.,)])", r"\1", line) for line in map(words, parts) if line]


def changed(record):
    """The New Zealand date on which the website last changed this record. WordPress gives it in UTC."""
    moment = datetime.fromisoformat(record["modified_gmt"]).replace(tzinfo=timezone.utc)
    return moment.astimezone(nztime.NZ).date().isoformat()


def reply(url, kind):
    data = json.loads(fetch(url, HOSTS, accept="application/json"))
    if not isinstance(data, kind) or (kind is dict and data.get("status") != "publish"):
        raise Changed(f"{url.split('?')[0]} did not return the published record")
    return data


def price(text):
    parts = re.fullmatch(r"\$(\d+(?:\.\d{2})?)", text)
    return float(parts[1]) if parts else 0.0 if plain(text) in ("free", "no charge") else None


def table(entry):
    """(rows and other charges of one fee table, skipped rows)."""
    title = words(entry["title"])
    head, *body = [{k: words(v) for k, v in row.items()} for row in entry["rows"]]
    columns = [k for k in sorted(head) if k != "col_1" and head[k]]
    good, skipped = [], []
    if not title or not columns or not head.get("col_1"):
        raise ValueError("no title or headings")
    for number, row in enumerate(body, 1):
        name, extra = row.get("col_1"), [v for k, v in row.items() if k != "col_1" and k not in columns and v]
        cells = [{"column": head[k], "printed": row.get(k) or None, "amount_nzd": price(row.get(k) or "")} for k in columns]
        if not name or extra or not any(c["printed"] for c in cells):
            skipped.append(f"{title}, row {number} ({' | '.join(v for v in row.values() if v)[:120] or 'blank'})")
            continue
        good.append({"kind": "fee", "table": title, head["col_1"].lower(): name, "prices": cells})
    good += [{"kind": "table note", "table": title, "text": line} for line in lines(entry.get("notes"))]
    return title, good, skipped


def fees(args):
    page = reply(FEES, dict)
    good, skipped, titles = [], [], []
    for entry in page["acf"]["fees"]:
        try:
            title, rows, left = table(entry)
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            skipped.append(f"fee table {words(entry.get('title') if isinstance(entry, dict) else '') or 'without a title'}: {exc}")
            continue
        titles.append(title)
        good += rows
        skipped += left
    if not any(c["amount_nzd"] for r in good for c in r.get("prices", [])):
        raise Changed("no readable fee" + (f" ({skipped[0]})" if skipped else ""))
    if args.table:
        wanted = re.findall(r"\w+", plain(args.table))
        keep = [t for t in titles if wanted and all(w in re.findall(r"\w+", plain(t)) for w in wanted)]
        lost = [note for note in skipped if note.startswith("fee table") and all(w in plain(note) for w in wanted)]
        if wanted and not keep and lost:
            raise Changed(f"that fee table is on the page but could not be read: {lost[0]}")
        if not keep:
            raise Invalid(f"no fee table matches {args.table!r}. Tables: " + "; ".join(titles))
        good = [r for r in good if r["table"] in keep]
    meta = {"source_url": page["link"], "latest_data": changed(page), "currency": "NZD", "tables": titles, "notes": [
        "latest_data is the day the fee page was last changed. Carefirst gives no start date for its fees.",
        "CSC means Community Services Card."]}
    note_skipped(meta, skipped)
    return good, meta


def day_list(text):
    """The weekdays that a printed label covers, or None."""
    found = re.findall("|".join(d[:3] + r"\w*" for d in DAYS), text)
    picks = [next(i for i, d in enumerate(DAYS) if d[:3] == f[:3]) for f in found]
    if len(picks) == 2 and re.search(r"\bto\b|-|\u2013", text) and picks[0] < picks[1]:
        return list(range(picks[0], picks[1] + 1))
    return picks or None


def clinic(record, statements):
    name = words(record["title"]["rendered"])
    acf = record["acf"]
    if not name or not words(acf["address"]):
        raise ValueError("no name or address")
    hours = [{"day": words(h["day"]), "time": words(h["time"])} for h in acf["office_hours"] or []]
    listed = [day_list(h["day"]) for h in hours]
    remarks = []
    if None in listed or not hours:
        remarks.append("the printed days could not all be read" if hours else "no opening hours are given")
    else:
        flat = [d for days in listed for d in days]
        missing = [DAYS[d] for d in range(7) if d not in flat]
        twice = [DAYS[d] for d in range(7) if flat.count(d) > 1]
        if missing:
            remarks.append("the clinic page gives no hours for " + " or ".join(missing))
        if twice:
            remarks.append("the clinic page lists " + " and ".join(twice) + " more than once")
    short = plain(name).removeprefix("carefirst ")
    said = [s for s in statements if short in plain(s) or re.search(r"\ball (?:of )?our clinics\b", plain(s))]
    clear = said and all(WELCOME.search(plain(s)) and not REFUSE.search(plain(s)) for s in said)
    return {"clinic": name, "address": words(acf["address"]), "phone": words(acf.get("phone")) or None, "hours": hours,
            "new_patients": "welcome" if clear else "read enrolment_statement" if said else "not stated",
            "enrolment_statement": " ".join(said) or None, "remarks": remarks, "page_changed": changed(record),
            "source_url": record["link"]}


def clinics(args):
    held = reply(CLINICS, list)
    page = reply(ENROL, dict)
    if not held or len(held) >= PAGE_SIZE:
        raise Changed(f"unexpected number of clinics: {len(held)}")
    statements = [s for line in lines(page["content"]["rendered"]) for s in re.split(r"(?<=[.!?])\s+", line)
                  if re.search(r"\bnew (?:patients|enrolments)\b", plain(s))]
    good, skipped = [], []
    for record in held:
        try:
            good.append(clinic(record, statements))
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            skipped.append(f"{record.get('slug') if isinstance(record, dict) else 'a record'}: {exc}")
    if not good:
        raise Changed(f"no readable clinic ({skipped[0]})")
    good.sort(key=lambda r: r["clinic"])
    names = [r["clinic"] for r in good]
    if args.clinic:
        good = [r for r in good if plain(args.clinic) and plain(args.clinic) in plain(r["clinic"])]
        lost = [note for note in skipped if plain(args.clinic) and plain(args.clinic) in plain(note)]
        if not good and lost:
            raise Changed(f"that clinic is listed but could not be read: {lost[0]}")
        if not good:
            raise Invalid(f"no clinic matches {args.clinic!r}. Clinics: " + "; ".join(names))
    meta = {"source_url": page["link"], "latest_data": changed(page), "clinics": names, "notes": [
        "latest_data is the day the enrolment page was last changed. Each clinic has its own page_changed.",
        "Opening hours do not cover public holidays."]}
    if not statements:
        meta["notes"].append("The enrolment page says nothing about new patients now.")
    note_skipped(meta, skipped)
    return good, meta


def after_hours(_args):
    page = reply(AFTER, dict)
    text = lines(page["content"]["rendered"])
    if not text or not re.search(r"\b0800\b", " ".join(text)):
        raise Changed("the after-hours page no longer gives a phone number")
    return ([{"kind": "advice", "text": line} for line in text],
            {"source_url": page["link"], "latest_data": changed(page), "partial": False,
             "notes": ["latest_data is the day the after-hours page was last changed."]})


def answer(args):
    try:
        return {"fees": fees, "clinics": clinics, "after-hours": after_hours}[args.command](args)
    except (KeyError, TypeError, AttributeError) as exc:
        raise Changed(f"the website data has a new layout ({exc!r})") from exc


def show(args, found, meta):
    last = None
    for r in found:
        if args.command == "after-hours":
            print(r["text"])
        elif args.command == "clinics":
            print(f"{r['clinic']}: {r['address']}. Phone {r['phone'] or 'not given'}")
            print("  " + "; ".join(f"{h['day']}: {h['time']}" for h in r["hours"]))
            print(f"  New patients: {r['new_patients']}" + (f". {r['enrolment_statement']}" if r["enrolment_statement"] else ""))
            for line in r["remarks"]:
                print("  Check:", line)
        else:
            if r["table"] != last:
                last = r["table"]
                print(last)
            if r["kind"] == "table note":
                print("  " + r["text"])
            else:
                name = next(v for k, v in r.items() if k not in ("kind", "table", "prices"))
                print(f"  {name}: " + ", ".join(f"{c['column']} {c['printed'] or 'not given'}" for c in r["prices"]))


def build():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("fees", help="fee tables by age and card")
    one.add_argument("--table", help='words in a table title, such as "casual" or "enrolled GP"')
    two = sub.add_parser("clinics", help="addresses, hours and new patient statement")
    two.add_argument("--clinic", help="part of a clinic name, such as Moturoa")
    three = sub.add_parser("after-hours", help="Carefirst's after-hours advice")
    for command in (one, two, three):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv=None):
    return run(argv, build(), answer, show, "https://carefirst.co.nz/fees/", PUBLISHER, None)


if __name__ == "__main__":
    raise SystemExit(main())
