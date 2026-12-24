#!/usr/bin/env python3
"""Read the Northern Territory driver and rider licence schedule."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "nt.gov.au"
URL = f"https://{HOST}/driving/licence/fees/driver-and-rider-licence-fees"
OWNER = "Northern Territory Government"
LICENCE = "Copyright Northern Territory Government. Reuse restricted."
NT = timezone(timedelta(hours=9, minutes=30))
SECTIONS = {
    "test": "Test and examination",
    "learner": "Learner, provisional and restricted licence",
    "open": "Open licence - new or renewal",
    "replacement": "Licence replacement or amendment",
    "history": "History search",
    "age": "Evidence of age",
    "lock": "Alcohol ignition lock and subsidies",
}
WARNING = ("Page modification date may be old. Effective dates and current charges unknown. "
           "Fees are subject to regulatory change. AUD as listed, no personal quote.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def require(condition):
    if not condition:
        raise ValueError("incomplete or changed fee schedule")


def fees(key, section):
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", section, re.S)
    headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    expected = {"learner": ["Licence type", "Validity period", "Fee"],
                "open": ["Validity period", "Fee"], "lock": ["Description", "Subsidy fee"]}
    require(headers == expected.get(key, ["Description", "Fee"]))
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    require(rows and len(rows) == body.count("<tr") == body.count("</tr>"))
    for row in rows:
        cells = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        require(len(cells) == len(headers) and all(cells) and clean(row) == " ".join(cells))
        term = cells[-2] if "Validity period" in headers else None
        item = SECTIONS[key] if key == "open" else cells[0]
        amount = cells[-1]
        require(re.fullmatch(r"\$[\d,]+(?:\.\d{2})?(?: per month)?|NIL|Included in monthly rental", amount))
        yield dict(group=key, section=SECTIONS[key], kind=headers[-1], item=item, validity=term, amount=amount)


def parse(page, now):
    require("<h1>Driver and rider licence fees</h1>" in page and "</html>" in page
            and not re.search(r"""rel=['"]next""", page) and "\ufffd" not in page)
    stamp, = re.findall(r"Page generated: ([^\r\n]+)", page)
    generated = datetime.strptime(stamp.strip(), "%d %B %Y %H:%M:%S").replace(tzinfo=NT)
    modified, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    edited = datetime.strptime(modified, "%Y-%m-%d %H:%M:%S")
    require(edited <= generated.replace(tzinfo=None) and -timedelta(minutes=5) <= now - generated <= timedelta(days=1))
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", page, flags=re.S)
    require(page.count("<table") == len(SECTIONS) == page.count("</table>"))
    sections = dict(zip([clean(h) for h in parts[1::2]], parts[2::2]))
    require(len(sections) == len(parts[1::2]) and set(SECTIONS.values()) <= sections.keys())
    rows = []
    for key, title in SECTIONS.items():
        section = sections[title]
        if key == "lock":
            intro = clean(section.split("<table")[0])
            application, = re.findall(r"The application fee for an alcohol ignition lock licence is (\$[\d,]+(?:\.\d{2})?)\.", intro)
            require("unscheduled services" in intro and "Low income" in intro)
            rows.append(dict(group=key, section=title, kind="Fee", item="Alcohol ignition lock licence application",
                             validity=None, amount=application))
        rows.extend(fees(key, section))
    return edited.date().isoformat(), generated.isoformat(), rows, intro


def lookup(args):
    page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    modified, generated, rows, intro = parse(page, datetime.now(timezone.utc))
    selected = [r for r in rows if args.group in ("all", r["group"])]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=modified)
    meta.update(page_generated=generated, total=len(rows), returned=len(selected), currency="AUD",
                paging_complete=True, effective_date=None, warning=WARNING)
    if args.group in ("all", "lock"):
        meta["lock_conditions"] = intro
    return result_envelope(selected, meta)


def display(data):
    m = data["meta"]
    print(OWNER, URL, "| page modified", m["latest_data"], "| generated", m["page_generated"],
          "| retrieved", m["retrieved_at"])
    print(WARNING)
    print(m["returned"], "of", m["total"], "entries | all sections read")
    if "lock_conditions" in m:
        print(m["lock_conditions"])
    for r in data["results"]:
        print(r["section"], r["item"], r["validity"] or "term unspecified", r["kind"], r["amount"], sep=" | ")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", choices=["all", *SECTIONS])
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = str(exc) if code == 2 else "cannot verify fee schedule or dates"
        if code in (4, 5):
            message = f"network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
