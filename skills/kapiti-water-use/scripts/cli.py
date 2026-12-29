#!/usr/bin/env python3
"""Read daily Kāpiti Coast water use and potable supply sources."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.kapiticoast.govt.nz"
URL = "https://www.kapiticoast.govt.nz/services/waters/water-supply/water-use/"
OWNER = "Kāpiti Coast District Council"
NOTE = ("Daily figures as published. Measurement day unknown. Report and footer updates may differ. "
        "Source groups and consumption areas have different boundaries.")
SUPPLY = "Potable water source"
USE = "Daily water consumption"
GROUPS = {SUPPLY: ("Paraparaumu/Waikanae/Raumati", "Ōtaki", "Paekākāriki"),
          USE: ("Waikanae", "Paraparaumu/Raumati", "Paekākāriki", "Ōtaki")}
HIDDEN = re.compile(r"<(?:del|s|strike|style|template|script)\b|\bhidden\b|line-through|display\s*:\s*none"
                    r"|visibility\s*:\s*collapse|\ufffd", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(condition):
    if not condition:
        raise ValueError("Incomplete or changed council water report")


def clean(raw):
    # Separate displayed lines without splitting numbers across inline formatting.
    raw = re.sub(r"</?(?:br|p|div)\b[^>]*>", " ", raw, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", raw)).split())


def single(pattern, raw):
    match, = re.findall(pattern, raw, re.S)
    return match


def grid(raw):
    body = single(r"<tbody>(.*?)</tbody>", raw)
    outside = raw.replace(body, "")
    require(not HIDDEN.search(html.unescape(outside)) and not clean(outside))
    require(not re.search(r"<t[dh]\b", outside))
    require(not re.search(r"""(?:row|col)span\s*=\s*(?!["']1["'])""", body, re.I))
    rows = []
    for row in re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S):
        cells = re.findall(r"<td\b[^>]*>.*?</td>", row, re.S)
        require(cells and len(cells) == row.count("<td") == row.count("</td>"))
        require(re.fullmatch(r"<tr\b[^>]*>\s*</tr>", re.sub(r"<td\b[^>]*>.*?</td>", "", row, flags=re.S)))
        require(not HIDDEN.search(html.unescape(row.split(">")[0])))
        rows.append([None if HIDDEN.search(html.unescape(c)) else clean(c) for c in cells])
    require(not re.sub(r"<tr\b[^>]*>.*?</tr>", "", body, flags=re.S).strip())
    require(rows and all(len(r) == len(rows[0]) for r in rows))
    if all(v == "" for v in rows[-1]):
        rows.pop()
    return rows


def reading(kind, area, values):
    row = dict(measure=kind, area=area)
    if kind == USE:
        amount, = values
        require(amount and re.fullmatch(r"(?:[0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3})+) litres", amount))
        row["litres"] = int(amount.split()[0].replace(",", ""))
    else:
        river, bore = values
        require(river and bore and re.fullmatch(r"[0-9]{1,3}% River", river)
                and re.fullmatch(r"[0-9]{1,3}% Bore", bore))
        a, b = int(river.split("%")[0]), int(bore.split("%")[0])
        require(a + b == 100)
        row.update(river_percent=a, bore_percent=b)
    return row


def borefield_dates(paragraphs, updated):
    """Keep these historical dates separate from the seven daily readings."""
    dates, skipped = {}, []
    if not paragraphs:
        return dates, skipped
    for purpose in ("river recharge", "water supply"):
        prefix = f"The Waikanae borefield was last used for {purpose} on "
        try:
            raw, = [p for p in paragraphs if clean(p).startswith(prefix)]
            require(not HIDDEN.search(html.unescape(raw)))
            stamp = clean(raw).removeprefix(prefix).removesuffix(".")
            when = datetime.strptime(stamp, "%d %B %Y").date()
            require(when <= updated)
            dates[purpose.replace(" ", "_")] = when.isoformat()
        except ValueError:
            skipped.append(purpose)
    return dates, skipped


def parse(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.rstrip().endswith("</html>") and "<!--" not in page
            and not re.search(r"""<a\b[^>]*\bhref\s*=\s*["']?\?page=\d+""", page, re.I)
            and not re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\b)?next\b|pagination""", page, re.I))
    main = single(r"<main>(.*?)</main>", page)
    require("<h1>Sources and consumption rates</h1>" in main and "This page is updated daily." in main)
    tables = re.findall(r"<table\b.*?</table>", main, re.S)
    require(len(tables) == main.count("<table") == main.count("</table>") == 2)
    outside = re.sub(r"<table\b.*?</table>", "", main, flags=re.S)
    history = [p for p in re.findall(r"<p\b[^>]*>.*?</p>", outside, re.S)
               if clean(p).startswith("The Waikanae borefield was last used for ")]
    for paragraph in history:
        outside = outside.replace(paragraph, "")
    require(not HIDDEN.search(html.unescape(outside)))
    label, = [clean(p) for p in re.findall(r"<p\b[^>]*>.*?</p>", main, re.S) if "Page last update" in p]
    require(label.startswith("Page last update "))
    stamp = label.removeprefix("Page last update ")
    updated = datetime.strptime(stamp, "%A %d/%m/%Y").date()
    footer = datetime.strptime(single(r'<div class="pdate">Updated ([^<]+)</div>', main), "%d %B %Y").date()
    require(updated.strftime("%A") == stamp.split()[0] and footer <= today)
    age = (today - updated).days
    if age < 0:
        raise ValueError("Water report update is future dated")
    results, skipped = [], []
    for kind, anchor in ((SUPPLY, "potablewater"), (USE, "daily")):
        table = single(fr'<h2><a id="{anchor}"></a>{kind}</h2>\s*(<table\b.*?</table>)', main)
        try:
            rows = grid(table)
            require(len(rows) == (3 if kind == SUPPLY else 2))
            headings = {plain(area): area for area in GROUPS[kind]}
            names = [headings.get(plain(re.sub(r"\s*/\s*", "/", cell or ""))) for cell in rows[0]]
        except ValueError:
            skipped.extend(f"{kind} / {area}" for area in GROUPS[kind])
            continue
        for area in GROUPS[kind]:
            try:
                require(names.count(area) == 1)
                idx = names.index(area)
                results.append(reading(kind, area, [r[idx] for r in rows[1:]]))
            except ValueError:
                skipped.append(f"{kind} / {area}")
        # A renamed or duplicate heading can also account for a missing area.
        missing = sum(area not in names for area in GROUPS[kind])
        extra = [i+1 for i, name in enumerate(names) if name not in GROUPS[kind] or name in names[:i]]
        for pos in extra[missing:]:
            skipped.append(f"{kind} / unrecognised or duplicate column {pos}")
    require(results)
    return updated, footer, age, results, skipped, borefield_dates(history, updated)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    try:
        parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=18, max_bytes=800000, expect_json=False)
        if final != URL:
            raise ValueError("Redirected water report")
        page = raw.decode("utf-8", "replace")
        updated, footer, age, rows, skipped, (dates, missing) = parse(page, datetime.now(NZ).date())
        meta = provenance(URL, OWNER, licence="© Kāpiti Coast District Council. Reuse subject to council conditions.",
                          latest_data=updated.isoformat())
        meta.update(footer_updated=footer.isoformat(), age_days=age, timezone="Pacific/Auckland",
                    measurement_day=None, note=NOTE, total=len(rows) + len(skipped), returned=len(rows),
                    partial=bool(skipped or missing), skipped_count=len(skipped), skipped=skipped, paging_complete=True,
                    waikanae_borefield_last_used=dates, borefield_skipped=missing, borefield_skipped_count=len(missing))
        if age > 3:
            meta["note"] += " Report over three days old. Current use unknown."
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify water report: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print("Report updated", m["latest_data"], f"(age in days {m['age_days']})", "footer updated",
              m["footer_updated"], m["timezone"])
        print(m["returned"], "of", m["total"], "readings.", m["note"])
        if m["skipped"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], sep="\n")
        for purpose, stamp in m["waikanae_borefield_last_used"].items():
            print("Waikanae borefield last used for", purpose.replace("_", " "), "on", stamp)
        if m["borefield_skipped"]:
            print("Skipped Waikanae borefield dates", m["borefield_skipped_count"], *m["borefield_skipped"], sep=" | ")
        for r in data["results"]:
            value = (f"{r['litres']:,} litres" if "litres" in r
                     else f"{r['river_percent']}% River, {r['bore_percent']}% Bore")
            print(r["measure"], r["area"], value, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
