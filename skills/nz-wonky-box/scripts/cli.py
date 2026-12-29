#!/usr/bin/env python3
"""Read the public Wonky Box contents for a New Zealand island."""
import argparse
from datetime import datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://www.wonkybox.nz/box-contents"
ZONE = "Pacific/Auckland"
TERMS = "Commercial copying or reuse requires permission. https://www.wonkybox.nz/terms-of-service-policies/terms-of-service"
WARNING = ("Date label has no year. Substitutions are possible. Public contents may differ "
           "from a particular delivery. Extras and personal exclusions are not included.")
TYPES = {"fruit & veg box": "mixed", "veg only box": "veg", "farmer's meat box": "meat",
         "fruit only box": "fruit"}
SIZES = {"small": {"mixed", "veg", "meat"}, "medium": {"mixed", "veg"},
         "large": {"mixed", "veg", "meat"}, "one": {"fruit"}}


BOX_COUNT = sum(map(len, SIZES.values()))


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def today():
    return datetime.now(NZ).date()


def check_date(label, current):
    # The weekly heading omits the year. Never attach an inferred year to it.
    match = re.fullmatch(r"([A-Za-z]+) (\d{1,2})(?:st|nd|rd|th)? ([A-Za-z]+)", label)
    if not match:
        raise ValueError(f"Unrecognised box date: {label}")
    for delta in range(-365, 29):
        day = current + timedelta(days=delta)
        if (match[1], int(match[2]), match[3]) == (day.strftime("%A"), day.day, day.strftime("%B")):
            return delta
    raise ValueError(f"Stale or unexpected weekly box date: {label}")


def parse(data, island, current):
    empty_page.whole_list(data)
    data = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", data, flags=re.I | re.S)
    headings = re.findall(r'<h1 class="h1-heading">([^<]+)</h1>', data)
    dates = re.findall(r'<h2 class="h2-heading color-swap">([^<]+)</h2>', data)
    if (headings != [island.title() + " Island"] or len(dates) != 1
            or "</html>" not in data or "\ufffd" in data):
        raise ValueError("Wrong island or incomplete Wonky Box contents page")
    label = clean(dates[0])
    delta = check_date(label, current)
    warning = WARNING
    if delta <= -7:
        warning = "Heading appears at least a week old. Current contents unknown. " + WARNING
    elif delta > 7:
        warning = "Heading appears more than a week ahead. Current contents unknown. " + WARNING
    sections = re.split(r'class="box-content-wrap full-width(?: last)?">', data)[1:]
    if len(sections) != len(SIZES) or data.count('class="bordered-wrap"') != BOX_COUNT:
        raise ValueError("Changed size or box count")
    rows, skipped = [], []
    for section, (size, expected) in zip(sections, SIZES.items()):
        title = re.match(r'\s*<div class="h2-heading">([^<]+)</div>', section)
        if not title or clean(title[1]).casefold() != ("one size" if size == "one" else size):
            raise ValueError("Unexpected box size heading")
        seen = set()
        for block in section.split('class="bordered-wrap">')[1:]:
            names = re.findall(r'<div class="h3-heading(?: fixed-heght)?">([^<]+)(?:<br/>)?</div>', block)
            # The live pages sometimes append an empty Webflow paragraph containing a zero-width joiner.
            contents = re.findall(
                r'<div class="box-content-list w-richtext">\s*<p>([^<]+)</p>\s*(?:<p>\u200d</p>\s*)?</div>',
                block,
            )
            if len(names) != 1:
                raise ValueError("Missing or repeated box label")
            kind = TYPES.get(clean(names[0]).casefold())
            if kind not in expected or kind in seen:
                raise ValueError("Duplicate or unknown box type")
            seen.add(kind)
            items = [clean(x) for x in contents[0].split("*")] if len(contents) == 1 else []
            # Some published lists end with an asterisk followed by whitespace.
            if items and not items[-1]:
                items.pop()
            if (len(items) < 2 or not all(items) or block.count("box-content-list") != 1
                    or "w-condition-invisible" in block):
                skipped.append(f"{size} {kind}")
                continue
            rows.append(dict(size=size, type=kind, label=clean(names[0]), items=items))
        if seen != expected:
            raise ValueError("Missing box types")
    if skipped:
        warning += f" Skipped {len(skipped)} unreadable boxes: {', '.join(skipped)}."
    if not rows:
        raise ValueError(warning)
    return label, rows, warning


def fetch(island):
    data = nzfetch.fetch_text(f"{ROOT}/{island}-island", timeout=12, max_bytes=600_000,
                              allowed_hosts={"www.wonkybox.nz"}, same_page=True)
    return parse(data, island, today())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("island", choices=["north", "south"])
    parser.add_argument("--size", choices=SIZES)
    parser.add_argument("--type", choices=tuple(TYPES.values()))
    parser.add_argument("--json", action="store_true")
    url = ROOT

    def meta(date=None):
        return provenance(url, "Wonky Limited", licence=TERMS, latest_data=date)

    try:
        args = parser.parse_args(argv)
        url = f"{ROOT}/{args.island}-island"
        if args.size and args.type and args.type not in SIZES[args.size]:
            raise InputError("Box type not listed in this size")
        label, rows, warning = fetch(args.island)
        matches = [r for r in rows if (not args.size or args.size == r["size"])
                   and (not args.type or args.type == r["type"])]
        if not matches:
            raise ValueError("No readable contents for this selection. " + warning)
        result = result_envelope(matches, dict(meta(label), island=args.island, time_zone=ZONE,
                                                total=len(matches), scanned=BOX_COUNT, partial=len(rows) < BOX_COUNT,
                                                paging_complete=True, warning=warning))
    except InputError as exc:
        result = error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", meta())
    except ValueError as exc:
        result = error_envelope(6, str(exc), meta())
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{args.island.title()} Island — {label} ({ZONE}) — {len(matches)} of {BOX_COUNT} boxes")
        print(warning)
        for row in matches:
            print(row["size"], row["label"], ", ".join(row["items"]), sep=" — ")
        print("Wonky Limited", url, "retrieved", result["meta"]["retrieved_at"])
        print(TERMS)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
