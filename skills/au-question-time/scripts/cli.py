#!/usr/bin/env python3
"""Search Australian federal Question Time blocks in archived Hansard."""
import argparse
import html
import unicodedata
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://data.openaustralia.org.au/origxml/"
PUBLISHER = "Commonwealth of Australia, parliamentary Hansard via OpenAustralia Foundation"
LICENCE = "CC BY-NC-ND 3.0 per OpenAustralia"
HOUSES = {"house": ("representatives_debates", "House of Reps"), "senate": ("senate_debates", "Senate")}
NOTE = ("Opening speaker only. Paragraphs may include other speakers and interjections. "
        "Blocks are in file order and are not matched into pairs.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def one(node, path):
    children = node.findall(path)
    if len(children) != 1:
        raise ValueError(f"Missing or repeated {path}")
    return children[0]


def text(node):
    value = " ".join("".join(node.itertext()).split())
    if not value or "\ufffd" in value:
        raise ValueError(f"Missing or unreadable {node.tag}")
    return value


def speaker_names(label):
    """Keep the printed label and also match 'Given Family' with or without middle names."""
    yield label
    family, comma, given = label.partition(",")
    if comma and family.strip() and given.strip():
        given = re.sub(r"^Sen\.?\s+|\s+MP$", "", given.strip(), flags=re.I)
        yield f"{given} {family}"
        if len(given.split()) > 1:
            yield f"{given.split()[0]} {family}"


def optional_label(talker, tag):
    labels = talker.findall(tag)
    if len(labels) != 1 or len(labels[0]):
        return None
    value = (labels[0].text or "").strip()
    return value if value and "\ufffd" not in value else None


def record(node, topic, position):
    talker = one(one(node, "talk.start"), "talker")
    speaker = text(one(talker, "name"))
    member = text(one(talker, "name.id"))
    body = one(one(node, "talk.text"), "body")
    anchor = body.find(".//a")
    if (anchor is None or anchor.get("href") != member
            or anchor.get("type") != "Member" + node.tag.title()):
        raise ValueError("Opening speaker or block type could not be verified")
    paragraphs = list(body.iter("p"))
    if not paragraphs or "".join("".join(body.itertext()).split()) != "".join(
            "".join("".join(p.itertext()).split()) for p in paragraphs):
        raise ValueError("Unexpected transcript layout")
    if any("".join(child.itertext()).strip() for child in node.findall("./*/talk.text")):
        raise ValueError("Additional nested transcript")
    return dict(position=position, kind=node.tag, topic=topic, opening_speaker=speaker,
                opening_electorate=optional_label(talker, "electorate"),
                opening_party=optional_label(talker, "party"),
                page=text(one(talker, "page.no")), paragraphs=[text(p) for p in paragraphs])


def parse(body, chamber, sitting):
    if not body.strip() or b"<!DOCTYPE" in body or b"<!ENTITY" in body:
        raise ValueError("Empty file or unexpected XML declarations")
    root = ET.fromstring(body)
    header = one(root, "session.header")
    proof = text(one(header, "proof"))
    if (root.tag != "hansard" or text(one(header, "date")) != sitting or proof not in ("0", "1")
            or text(one(header, "chamber")) != HOUSES[chamber][1]):
        raise ValueError("Wrong Hansard chamber, date or proof marker")
    if any("next" in n.get("rel", "").casefold().split() for n in root.iter()):
        raise ValueError("Unexpected pagination in Hansard file")
    transcript = one(root, "chamber.xscript")
    rows, skipped, issues = [], [], []
    parents = {child: parent for parent in transcript.iter() for child in parent}
    debates = [d for d in transcript.iter("debate")
               if d.findtext("debateinfo/type", "").strip().upper() == "QUESTIONS WITHOUT NOTICE"]
    if not debates:
        raise ValueError("No verifiable Questions Without Notice section in this file")
    for section, debate in enumerate(debates, 1):
        blocks = [n for n in debate.iter() if n.tag in ("question", "answer")]
        if not blocks:
            issues.append(f"Section {section} has no structured blocks")
            continue
        # A renamed block can leave its speaker link behind while other blocks still parse.
        anchors = {a for node in blocks for a in node.iter("a")}
        if any(a.get("type") in ("MemberQuestion", "MemberAnswer") and a not in anchors
               for a in debate.iter("a")):
            issues.append(f"Section {section} has a question or answer link outside the recognised blocks")
        for node in blocks:
            pos = len(rows) + len(skipped) + 1
            try:
                info = one(parents[node], "subdebateinfo")
                topic = text(one(info, "title"))
                rows.append(record(node, topic, pos))
            except ValueError as exc:
                skipped.append(dict(position=pos, kind=node.tag, reason=str(exc)))
    if not rows:
        raise ValueError("No readable Question Time blocks")
    return rows, skipped, proof, issues


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="substring of topic, opening speaker or transcript")
    parser.add_argument("chamber", choices=list(HOUSES))
    parser.add_argument("date", help="sitting date YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not plain(args.search):
            raise InputError("Supply nonblank search text")
        try:
            sitting = date.fromisoformat(args.date)
            if args.date != sitting.isoformat() or sitting > datetime.now(ZoneInfo("Australia/Sydney")).date():
                raise ValueError
        except ValueError:
            raise InputError("Supply a past or current sitting date YYYY-MM-DD")
        url += HOUSES[args.chamber][0] + "/" + args.date + ".xml"
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"data.openaustralia.org.au"},
                                             timeout=20, max_bytes=8_000_000)
        if final != url:
            raise ValueError("Unexpected Hansard sitting redirect")
        rows, skipped, proof, issues = parse(body, args.chamber, args.date)
    except (ValueError, ZoneInfoNotFoundError, ET.ParseError, LookupError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, PUBLISHER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=args.date)
    note = ("Proof copy, subject to revision. " if proof == "1" else "") + NOTE
    term = plain(args.search or "")
    matches = [r for r in rows if any(term in plain(s) for s in
                                     (r["topic"], *speaker_names(r["opening_speaker"]), *r["paragraphs"]))]
    meta.update(chamber=args.chamber, sitting_date=args.date, proof_flag=proof,
                total_blocks=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                skipped_count=len(skipped), skipped=skipped, partial=bool(skipped), note=note)
    if issues:
        meta.update(partial=True, coverage_issues=issues)
    if not matches and meta["partial"]:
        return error_envelope(6, "No verified match in partial transcript", meta)
    return result_envelope(matches, meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(PUBLISHER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["chamber"], m["sitting_date"], m["returned"], "of", m["total_blocks"], "blocks")
        print(m["note"])
        for issue in m.get("coverage_issues", []):
            print("Partial results.", issue)
        for skip in m["skipped"]:
            print("Partial results, skipped", skip)
        for r in data["results"]:
            speaker = " | ".join(filter(None, (r["opening_speaker"], r["opening_electorate"], r["opening_party"])))
            print(f"#{r['position']} {r['topic']} | {r['kind']} | {speaker} | p{r['page']}")
            print(*r["paragraphs"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
