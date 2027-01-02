#!/usr/bin/env python3
"""Inland Revenue's published scam examples and the numbers it says it texts and calls from."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

SCAMS_URL = "https://www.ird.govt.nz/managing-my-tax/scams/latest-scams"
NUMBERS_URL = "https://www.ird.govt.nz/managing-my-tax/scams/when-we-phone-you"
PUBLISHER = "Inland Revenue"
LICENCE = "Crown copyright, CC BY 4.0"
STALE_DAYS = 365

NUMBERS_NOTE = ("A listed number does not prove a message or call is from Inland Revenue: caller and sender numbers "
                "can be faked. A number missing from the list is only not on this page, which leaves out the "
                "0800 numbers people use to call IRD.")
EXAMPLES_NOTE = ("IRD's own examples, not a list of every scam. It gives no date for each example. "
                 "Bracketed numbers point to marks on pictures that are only on the IRD page.")
# A web or email address inside IRD's description of a scam is never repeated.
ADDRESS = re.compile(r"\S*(?:://|www\.|@)\S*|\b[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}(?:/\S*)?")


class InputError(ValueError):
    """An argument problem that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


# --- reading a page -----------------------------------------------------------------------

def text(node) -> str:
    parts: list[str] = []

    def add(item) -> None:
        if isinstance(item, str):
            parts.append(item)
        elif item.tag not in ("script", "style"):
            for child in item.children:
                add(child)
    add(node)
    return " ".join("".join(parts).split())


def clean(value: str) -> str:
    return ADDRESS.sub("[address removed]", value)


def tagged(node, *tags: str) -> list:
    return [one for one in node.walk() if one.tag in tags]


def read_page(markup: str) -> tuple:
    """The page's main content and the date IRD says it last changed."""
    page = empty_page.read(markup)
    main = page.find("#main-content")
    updates = page.find(".ir-latest-date-value")
    if not page.ended or len(main) != 1 or len(updates) != 1:
        raise ValueError("IRD page is cut off or its layout has changed")
    shown = text(updates[0])
    for style in ("%d %b %Y", "%d %B %Y"):
        try:
            updated = datetime.strptime(shown, style).date()
            break
        except ValueError:
            continue
    else:
        raise ValueError(f"Unreadable IRD last updated date: {shown!r}")
    return main[0], updated


# --- numbers ------------------------------------------------------------------------------

def national(value: str) -> str:
    """One spelling for a number: '+64 4 832 5200' and '(04) 832-5200' are both 048325200."""
    digits = re.sub(r"\D", "", value)
    if value.strip().startswith("+"):
        digits = "00" + digits
    if digits.startswith("0064"):
        return "0" + digits[4:].lstrip("0")
    if digits.startswith("64") and len(digits) >= 10:
        return "0" + digits[2:].lstrip("0")
    return digits


def asked_number(value: str) -> str:
    if not re.fullmatch(r"\s*\+?[\d\s().\-]+", value) or not re.search(r"\d", value):
        raise InputError("--number takes digits only, for example 5678 or 04 832 5200. IRD lists no sender names")
    number = national(value)
    if not (3 <= len(number) <= 5 or (number.startswith("0") and 8 <= len(number) <= 17)):
        raise InputError("Give a 3 to 5 digit text number, or a full phone number with its area code or +64")
    return number


def parse_numbers(markup: str) -> dict:
    main, updated = read_page(markup)
    rows, skipped, says, kind = [], [], {}, None
    for node in main.walk():
        if node.tag == "h2":
            title = text(node).lower()
            kind = "text" if "text" in title or "sms" in title else "phone" if "phone" in title or "call" in title else None
        elif node.tag == "p" and kind and kind not in says:
            says[kind] = clean(text(node))
        elif node.tag == "li" and kind:
            line = text(node)
            found = re.fullmatch(r"(\+?\d[\d ()]*\d)\s*(?:[–—-]\s*(\S.*)|\((.+)\))?", line)
            if found:
                rows.append({"type": kind, "number": found[1].strip(), "purpose": found[2] or found[3],
                             "source_url": NUMBERS_URL})
            else:
                skipped.append(clean(line) or "(blank entry)")
    for need in ("text", "phone"):
        if not any(row["type"] == need for row in rows):
            raise ValueError(f"No {need} numbers found on the IRD page. Its layout has changed")
    return {"updated": updated, "rows": rows, "skipped": skipped, "says": says}


# --- examples -----------------------------------------------------------------------------

def channel_of(section: str) -> str:
    low = section.lower()
    for words, name in ((("email",), "email"), (("text", "sms"), "text"), (("website",), "website"),
                        (("phone", "call"), "phone")):
        if any(word in low for word in words):
            return name
    return "other"


def parse_examples(markup: str) -> dict:
    main, updated = read_page(markup)
    rows, skipped, says, section, heading, lead, seen = [], [], {}, "", "", "", 0
    for node in main.walk():
        if node.tag == "h2":
            heading, lead = clean(text(node)), ""
        elif node.tag == "p" and not node.inside("section"):
            lead = clean(text(node))
        elif node.tag == "li" and heading and not node.inside("section"):
            # "We will not send you:" gives these points their meaning, so it stays with them.
            says.setdefault(heading, {"intro": lead, "points": []})["points"].append(clean(text(node)))
        elif node.tag == "button" and "accordion-toggle" in node.classes():
            section = text(node)
        elif node.tag == "section" and "vignette" in node.classes():
            seen += 1
            title = " ".join(text(one) for one in node.walk() if "vignette__header" in one.classes())
            signs = [clean(text(one)) for one in tagged(node, "li")]
            words = [clean(text(one)) for one in tagged(node, "p")
                     if not any("quick-links" in link.get("class") for link in tagged(one, "a"))]
            words = [one for one in words if one]
            signs = [one for one in signs if one]
            if not title or not (signs or words):
                skipped.append(clean(title) or f"untitled example {seen}")
                continue
            rows.append({"type": "example", "channel": channel_of(section), "title": clean(title),
                         "description": words, "signs": signs, "source_url": SCAMS_URL})
    if not rows:
        raise ValueError("No scam examples found on the IRD page. Its layout has changed")
    return {"updated": updated, "rows": rows, "skipped": skipped, "says": says}


# --- commands -----------------------------------------------------------------------------

def search_text(text: str) -> str:
    return unicodedata.normalize("NFD", empty_page.same(text)).replace("\u0304", "")


def run(args) -> tuple[dict, list]:
    wanted = asked_number(args.number) if args.command == "numbers" and args.number is not None else None
    words = search_text(args.search or "").split() if args.command == "examples" else []
    if wanted is not None and args.type:
        raise InputError("Use --number on its own. It checks text and phone numbers together")
    if args.command == "examples" and args.search is not None and not words:
        raise InputError("--search needs at least one word")
    url = NUMBERS_URL if args.command == "numbers" else SCAMS_URL
    markup = nzfetch.fetch_text(url, timeout=10, max_bytes=2_000_000, allowed_hosts={"www.ird.govt.nz"}, same_page=True)
    data = (parse_numbers if args.command == "numbers" else parse_examples)(markup)
    rows = data["rows"]
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=data["updated"].isoformat())
    meta.update(timezone="Pacific/Auckland", published=len(rows) + len(data["skipped"]))
    meta["ird_says"] = data["says"]
    if args.command == "numbers":
        rows = [row for row in rows if args.type in (None, row["type"])
                and (wanted is None or national(row["number"]) == wanted)]
        meta["note"] = NUMBERS_NOTE
        if wanted is not None:
            meta["number_asked"] = args.number
            meta["listed"] = bool(rows)
    else:
        rows = [row for row in rows if args.channel in (None, row["channel"]) and all(
            word in search_text(" ".join([row["title"], *row["description"], *row["signs"]])) for word in words)]
        meta["note"] = EXAMPLES_NOTE
    meta["returned"] = len(rows)
    meta["partial"] = bool(data["skipped"])
    warnings = []
    if data["skipped"]:
        meta["skipped"] = data["skipped"]
        warnings.append(f"{len(data['skipped'])} entries on the page could not be read: {'; '.join(data['skipped'])}")
        if wanted is not None and not rows:
            del meta["listed"]
    age = (datetime.now(NZ).date() - data["updated"]).days
    if age > STALE_DAYS:
        warnings.append(f"IRD last updated this page {age} days ago, on {data['updated']}")
    if warnings:
        meta["warnings"] = warnings
    return meta, rows


def show(args, meta: dict, rows: list) -> None:
    if args.command == "numbers":
        for kind, title in (("text", "Text messages"), ("phone", "Phone calls")):
            some = [row for row in rows if row["type"] == kind]
            if some:
                print(f"{title}. IRD says: {meta['ird_says'].get(kind, '')}")
                for row in some:
                    print(f"  {row['number']:<16} {row['purpose'] or '(no purpose given)'}")
        if not rows:
            print(f"{args.number} is not among the readable numbers on this IRD page." if meta["partial"]
                  else f"{args.number} is not on this IRD page.")
    else:
        for row in rows:
            print(f"[{row['channel']}] {row['title']}")
            for line in row["description"]:
                print(f"  {line}")
            for line in row["signs"]:
                print(f"  - {line}")
        if not rows:
            print("None of IRD's published examples match.")
        if args.channel is None and args.search is None:
            for heading, said in meta["ird_says"].items():
                print(f"{heading}, IRD's general points. {said['intro']}")
                for line in said["points"]:
                    print(f"  - {line}")
    print(f"\n{meta['returned']} of {meta['published']} published entries. {meta['note']}")
    for line in meta.get("warnings", []):
        print(f"Warning: {line}")
    print(f"{PUBLISHER} ({LICENCE}) {meta['source_url']}")
    print(f"Page last updated {meta['latest_data']} (NZ date), retrieved {meta['retrieved_at']}")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="Inland Revenue scam examples and published contact numbers", allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    numbers = sub.add_parser("numbers", help="numbers IRD says it texts and calls from", allow_abbrev=False)
    numbers.add_argument("--type", choices=("text", "phone"), help="only text senders or only phone numbers")
    numbers.add_argument("--number", help="is this number on IRD's list?")
    examples = sub.add_parser("examples", help="scam examples IRD describes", allow_abbrev=False)
    examples.add_argument("--channel", choices=("email", "text", "website", "phone", "other"))
    examples.add_argument("--search", help="words that must all appear in the example")
    for command in (numbers, examples):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    meta = provenance(NUMBERS_URL if "numbers" in argv[:1] else SCAMS_URL, PUBLISHER, licence=LICENCE)
    try:
        args = build_parser().parse_args(argv)
        meta, rows = run(args)
    except InputError as exc:
        failure = error_envelope(2, str(exc), meta)
    except nzfetch.Blocked as exc:
        failure = error_envelope(4, f"network error: blocked: {exc}", meta, retry_after=exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        failure = error_envelope(6, f"IRD page has moved or changed: {exc}", meta, retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        failure = error_envelope(5, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        failure = error_envelope(6, str(exc), meta)
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False))
        else:
            show(args, meta, rows)
        return 0
    if "--json" in argv:
        print(json.dumps(failure, indent=2, ensure_ascii=False))
    else:
        print(f"nz-ird-scam-examples: {failure['error']['message']}", file=sys.stderr)
    return failure["error"]["code"]


if __name__ == "__main__":
    raise SystemExit(main())
