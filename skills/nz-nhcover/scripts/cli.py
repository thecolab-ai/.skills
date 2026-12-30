#!/usr/bin/env python3
"""Read a topic and the transition between EQCover and NHCover."""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Natural Hazards Commission Toka Tū Ake"
BASE = "https://www.naturalhazards.govt.nz/insurance-and-claims/about-nhcover/"
LICENCE = ("CC BY-NC 4.0 unless otherwise stated. Non-commercial text extracts from "
           "naturalhazards.govt.nz owned by Natural Hazards Commission Toka Tū Ake. Formatting adapted.")
NOTE = ("NZD, NZ dates. Undated general guidance. Currency of terms unknown. "
        "Check when damage first occurred. No individual assessment.")
# Title and counts of headings, paragraphs, list items, amounts and percentages.
TOPICS = {
    "overview": ("Understand your insurance cover", 6, 14, 9, 1, 0),
    "home": ("Cover for your home", 6, 15, 11, 4, 0),
    "land": ("Limited cover for your land", 9, 24, 21, 2, 0),
    "excess": ("Excess for natural hazards cover claims", 6, 11, 2, 7, 2),
    "exclusions": ("What we don’t cover", 1, 6, 13, 0, 0),
    "notices": ("Section notices can affect your cover", 3, 10, 0, 0, 0),
    "changes": ("Changes to the building cap, levy, and excess", 3, 9, 4, 7, 0),
}
START = '<h2 class="c-accordion-block__title">'
END = r'<h2 class="c-block-title c-block-title--margin">\s*Translations and accessible formats\s*</h2>'
BLOCK = re.compile(r'<(p|li|h[234])\b[^>]*>(.*?)</\1>', re.S)
AMOUNT = re.compile(r"\$(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{2})?(?=\.?(?: |$))")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def parse(page):
    pieces = re.split(END, page)
    if (len(pieces) != 2 or "</html>" not in pieces[1] or "\ufffd" in page or
            not re.search(r'<h1 class="c-hero-block__title">\s*About natural hazards cover\s*</h1>', page)
            or re.search(r'\brel\s*=\s*["\x27]?next\b|[?&]page=', page, re.I) or page.count(START) != len(TOPICS)):
        raise ValueError("Missing or unexpected NHCover page structure.")
    rows, skipped = {}, []
    sections = pieces[0].split(START)[1:]
    for key, section in zip(TOPICS, sections, strict=True):
        title, _, body = section.partition("</h2>")
        blocks = BLOCK.findall(body)
        lines = [("- " if tag == "li" else "") + clean(text) for tag, text in blocks]
        text = " ".join(lines)
        actual = (clean(title), sum(t.startswith("h") for t, _ in blocks),
                  body.count("</p>"), body.count("</li>"), text.count("$"), text.count("%"))
        if plain(actual[0]) != plain(TOPICS[key][0]):
            raise ValueError(f"Unexpected {key} heading.")
        if (actual[1:] != TOPICS[key][1:] or len(blocks) != sum(actual[1:4]) or
                clean(BLOCK.sub("", body)) or any(not clean(v) for _, v in blocks) or
                re.search(r'<(?:p|li|h[234])\b', "".join(v for _, v in blocks)) or
                len(AMOUNT.findall(text)) != actual[4]):
            skipped.append(key)
            continue
        rows[key] = dict(topic=key, title=actual[0], lines=lines)
    if "overview" in skipped:
        raise ValueError("Incomplete insurance or transition context.")
    overview = rows["overview"]["lines"]
    context = overview[:10]
    if not all(word in " ".join(context) for word in ("fire insurance", "1 July 2024", "NHCover", "EQCover")):
        raise ValueError("Missing insurance or transition context.")
    hazards = overview[17:27]
    if (plain(hazards[0]) != "natural hazards youre covered for" or
            not all(line.startswith("- ") for line in hazards[2:9]) or
            not any(re.search(r"storm or flood \(land (?:cover )?only\)", plain(line))
                    for line in hazards[2:9])):
        raise ValueError("Unrecognised hazards list.")
    return rows, context, hazards, skipped


def run(argv):
    meta = provenance(BASE, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("topic", choices=TOPICS)
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        body, _, final = nzfetch.fetch_bytes(BASE, allowed_hosts={"www.naturalhazards.govt.nz"},
                                             timeout=18, max_bytes=500_000, expect_json=False)
        if final.rstrip("/") != BASE.rstrip("/"):
            raise ValueError("Redirect changed the NHCover page.")
        rows, context, hazards, skipped = parse(body.decode("utf-8"))
        meta = provenance(BASE, OWNER, licence=LICENCE)
        meta.update(note=NOTE, topics=len(TOPICS), returned=0, total=1, paging_complete=True,
                    skipped_count=len(skipped), skipped=skipped)
        if skipped:
            meta["note"] += f" Skipped {len(skipped)} incomplete topics: " + ", ".join(skipped)
            if args.topic in skipped or (args.topic == "home" and "changes" in skipped):
                raise ValueError(meta["note"])
        if args.topic in {"home", "land", "exclusions"}:
            meta["covered_hazards"] = hazards
        if args.topic == "home":
            meta["cap_and_levy_changes"] = rows["changes"]["lines"]
        if args.topic != "overview":
            meta["insurance_and_transition"] = context
        meta["returned"] = 1
        return result_envelope([rows[args.topic]], meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify NHCover page: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        print(LICENCE)
        print("{source_url} | retrieved {retrieved_at}".format(**out["meta"]))
        print(out["meta"]["note"])
        print(*out["meta"].get("insurance_and_transition", []), sep="\n")
        if "covered_hazards" in out["meta"]:
            print(*out["meta"]["covered_hazards"], sep="\n")
        row, = out["results"]
        print(row["title"], *row["lines"], sep="\n")
        if "cap_and_levy_changes" in out["meta"]:
            print(TOPICS["changes"][0], *out["meta"]["cap_and_levy_changes"], sep="\n")
        print("1 selected topic of 7. Single page.")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
