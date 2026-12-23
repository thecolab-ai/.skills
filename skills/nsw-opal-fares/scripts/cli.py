#!/usr/bin/env python3
"""Read one NSW Opal passenger fare page for personal trip planning."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Transport for NSW"
HOST = "transportnsw.info"
BASE = "https://transportnsw.info/tickets-fares/fares/"
TITLES = {"adult": "Adult", "child": "Child", "concession": "Concession", "gold": "Senior and pensioner"}
MODES = {"train": "Metro and train fares", "bus": "Bus fares", "ferry": "Ferry fares",
         "light-rail": "Light rail fares"}
RIGHTS = "Transport for NSW. Personal trip planning only. No commercial use."
NOTICE = ("AUD. NSW local days (Australia/Sydney). Effective and page update dates unknown. "
          "Opal network only. Sydney Airport train stations incur an additional access fee. "
          "Private ferry OpalPay prices and benefits may differ. "
          "No trip calculation, eligibility assessment or single ticket prices.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Unexpected fare page format")


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def content(item, stream):
    value = item["content"]
    # Larger accordion bodies may be separate byte-counted text records.
    if re.fullmatch(r"\$[a-f0-9]+", value):
        marker, = re.finditer(r"(?m)^" + value[1:] + r":T([a-f0-9]+),", stream)
        size = int(marker[1], 16)
        raw = stream[marker.end():].encode("utf-8")
        require(0 < size <= len(raw))
        value = raw[:size].decode("utf-8")
    return value


def elements(raw, tag):
    matches = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", raw, re.S)
    require(matches and len(matches) == len(re.findall(rf"<{tag}\b", raw)) == raw.count(f"</{tag}>"))
    return matches


def table(raw, mode, passenger):
    require(not re.search(r"rowspan|colspan|<img|<script", raw, re.I))
    body, = elements(raw, "table")
    header, = elements(body, "thead")
    data, = elements(body, "tbody")
    head, = elements(header, "tr")
    labels = [clean(x) for x in elements(head, "th")]
    gold = passenger == "gold"
    name = "Gold Opal" if gold else TITLES[passenger]
    simple = mode == "ferry" and not gold
    expected = ["Distance", name + (" fare" if gold or simple else " peak fare")]
    if not simple:
        expected.append(name + " off peak fare")
    require([label.replace("off-peak", "off peak") for label in labels] == expected)
    records = elements(data, "tr")
    require(elements(body, "tr") == [head, *records] and clean(body) == clean(header + " " + data))
    rows = []
    end = 0
    special = False
    for record in records:
        values = [clean(x) for x in elements(record, "td")]
        require(len(values) == len(labels) and clean(record) == " ".join(values))
        band, *fares = values
        stockton = bool(re.fullmatch(r"Newcastle Stockton ferry(?: 0-3 km)?", band))
        if stockton:
            require(mode == "ferry" and not special)
            special = True
        else:
            match = re.fullmatch(r"(\d+)\s*(?:[-–]\s*(\d+)|\+)\s*km", band)
            require(match and int(match[1]) == end)
            next_end = int(match[2]) if match[2] else None
            require(next_end is None or next_end > end)
            end = next_end
        price = r"\$[0-9]+\.[0-9]{2}"
        if stockton and simple:
            price += r" \(\$[0-9]+\.[0-9]{2} off-peak\)"
        elif gold and mode == "ferry" and not stockton:
            price += r" \(daily cap\)"
        require(all(re.fullmatch(price, v) for v in fares))
        rows.append({"mode": mode, "band_or_service": band, "fares_aud": dict(zip(labels[1:], fares))})
    require(end is None and len(rows) >= 2 and special == (mode == "ferry"))
    require(clean(data) == clean(" ".join(records)))
    notes = clean(raw.split("</table>")[1])
    if mode == "train":
        require("station access fee" in notes)
    elif mode == "ferry":
        require("Private ferries" in notes and "OpalPay" in notes)
    else:
        require(not notes)
    return rows


def parse(page, passenger):
    require(page.count("</html>") == 1 and "\ufffd" not in page
            and not re.search(r"""rel=['"]next|<meta [^>]*(?:modified|published)""", page, re.I))
    require("<title>" + TITLES[passenger] + " Opal fares | transportnsw.info</title>" in page)
    visible = clean(re.sub(r"<script\b.*?</script>", "", page, flags=re.S))
    caps, = re.findall(r"within the Opal network[. ]+(?:and you|You) never pay more than:?\s*(.*?) Find out more", visible)
    require("The Opal week runs from Monday to Sunday." in caps and "Sydney Airport station access fee" in caps
            and "separate weekly cap" in caps and "fare discount" in caps and "public holidays" in caps)
    amounts = re.findall(r"\$[0-9]+(?:\.[0-9]{2})?(?= )", caps)
    require(len(amounts) == caps.count("$") == (1 if passenger == "gold" else 3))
    require("a day" in caps and ("weekdays or weekends" in caps if passenger == "gold" else
            all(x in caps for x in ("a week", "to Thursday", "Friday", "Saturday", "Sunday"))))
    chunks = re.findall(r'<script>self\.__next_f\.push\((\[1,.*?\])\)</script>', page)
    stream = "".join(json.loads(m)[1] for m in chunks)
    start, = re.finditer(r'"items":(?=\[\{"id":"[^"]+","type":"paragraph--headless_accordion_item")', stream)
    items, _ = json.JSONDecoder().raw_decode(stream[start.end():])
    require(len(items) == stream.count("<table") == len(MODES))
    sections = {i["label"]: content(i, stream) for i in items if i["type"] == "paragraph--headless_accordion_item"}
    require(set(sections) == set(MODES.values()))
    rows = [r for mode, label in MODES.items() for r in table(sections[label], mode, passenger)]
    return rows, caps


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("passenger", choices=TITLES, help="gold for Senior/Pensioner, child for Child/Youth")
    parser.add_argument("--mode", choices=MODES, help="train includes metro")
    parser.add_argument("--json", action="store_true")
    meta = provenance(BASE + "adult-opal-fares", OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        slug = "senior-pensioner" if args.passenger == "gold" else args.passenger
        meta["source_url"] = BASE + slug + "-opal-fares"
        page = nzfetch.fetch_text(meta["source_url"], allowed_hosts={HOST}, timeout=15, max_bytes=1_500_000)
        rows, caps = parse(page, args.passenger)
        selected = [r for r in rows if not args.mode or r["mode"] == args.mode]
        meta.update(passenger=TITLES[args.passenger], caps_and_conditions=caps, notice=NOTICE,
                    total=len(rows), returned=len(selected), paging_complete=True, latest_data=None)
        result = result_envelope(selected, meta)
    except Invalid as exc:
        result = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        result = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                                f"Network failure: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
        result = error_envelope(6, "Cannot verify Opal fare tables and travel caps", meta)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(RIGHTS, meta["source_url"], meta["retrieved_at"])
        print("{passenger} · {returned} of {total} fare bands".format(**meta), NOTICE)
        print("Opal travel caps and conditions ·", caps)
        for row in result["results"]:
            print(row["mode"], row["band_or_service"], *(f"{k} {v}" for k, v in row["fares_aud"].items()), sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
