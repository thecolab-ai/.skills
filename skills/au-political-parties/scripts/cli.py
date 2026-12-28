#!/usr/bin/env python3
"""Look up political parties and branches on the Australian federal register."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.aec.gov.au"
URL = ROOT + "/Parties_and_Representatives/party_registration/Registered_parties/"
OWNER = "Australian Electoral Commission"
LICENCE = "© Commonwealth of Australia 2017, CC BY 4.0 with exceptions."
HOSTS = {"www.aec.gov.au"}


import html, re, unicodedata


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def required(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected text")
    return value.strip()


def day(value):
    return datetime.strptime(required(value), "%d %B %Y").date()


def source(page):
    relations = re.findall(r"""\brel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    if ("<h1>Register of political parties</h1>" not in page or "</html>" not in page
            or any("next" in html.unescape(rel.strip("'\"")).casefold().split() for rel in relations)):
        raise ValueError("Missing or incomplete AEC page")
    stamp, = re.findall(r'<div id="lastupdate"><strong>Updated:</strong>\s*([^<]+)</div>', page)
    path, = re.findall(r'\$\.getJSON\("([^"]+\.json)"', page)
    if not re.fullmatch(r"/Parties_and_Representatives/Party_Registration/Registered_parties/"
                        r"files/register-[0-9-]+\.json", path, re.I):
        raise ValueError("Unexpected register link")
    return day(stamp), ROOT + path


def normal(value):
    # The register mixes NSW and N.S.W., and often encloses a branch in brackets.
    return plain(re.sub(r"[(),]", " ", str(value).replace(".", "")))


def matches_name(query, value):
    # Keep literal substring searches, including punctuation in registered names.
    literal = plain(query)
    if literal in plain(value):
        return True
    term = normal(query)
    if not term:
        return False
    # Explicit brackets and dotted initials delimit words, even inside quotes.
    initials = re.fullmatch(r"(?:[a-z]\.)+[a-z]\.?", literal)
    if initials or literal.startswith("("):
        term = " " + term
    if initials or literal.endswith(")"):
        term += " "
    return term in f" {normal(value)} "


def label(value):
    name = required(value)
    if any(c in name for c in "<>\ufffd"):
        raise ValueError("Damaged name")
    return name


def party_name(raw):
    try:
        return label(raw["nameOfParty"])
    except (ValueError, KeyError, TypeError):
        return None


def entry(raw, parent, published):
    name = label(raw["nameOfParty"])
    abbr = raw["abbreviation"]
    flag = raw["isParliamentaryParty"]
    registered = day(raw["partyRegisterDate"])
    if (type(raw["id"]) is not int or raw["id"] <= 0 or registered > published
            or type(flag) is not bool):
        raise ValueError("Invalid party record")
    logo = raw.get("logoDataUri")
    registered_logo = None
    if "logoDataUri" in raw and logo is None:
        registered_logo = False
    elif isinstance(logo, str) and logo.startswith("data:image/"):
        registered_logo = True
    funding = raw.get("electionFundingPayments")
    return dict(id=raw["id"], name=name, abbreviation=None if abbr is None else label(abbr),
                parliamentary_party=flag, registered=registered.isoformat(),
                is_branch=parent is not None, parent=party_name(parent),
                registered_logo=registered_logo,
                wishes_to_receive_election_funding=funding if type(funding) is bool else None)


def listing(query):
    try:
        body, _, final = nzfetch.fetch_bytes(URL, expect_json=False,
                                            allowed_hosts=HOSTS, timeout=15, max_bytes=800_000)
        if final.removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected destination for the requested page")
        page = body.decode("utf-8", "replace")
    except nzfetch.UnexpectedReply as exc:
        if exc.status != 404:
            raise
        raise nzfetch.Blocked(
            "AEC page returned HTTP 404. Some cloud servers are refused. "
            "Try a home connection or check whether the register moved."
        ) from exc
    published, file_url = source(page)
    body, _, final = nzfetch.fetch_bytes(file_url, allowed_hosts=HOSTS, timeout=15, max_bytes=5_000_000,
                                         accept="application/json,*/*", expect_json=True)
    if final != file_url:
        raise ValueError("Unexpected register file destination")
    data = json.loads(body.decode("utf-8"))
    info, parties = data["Info"], data["Details"]
    stamp = re.fullmatch(r"/Date\(([0-9]{13})\)/", info["GeneratedOn"])
    if (not stamp or info["Title"] != "Register Of Political Parties" or set(data) != {"Info", "Details"}
            or not isinstance(parties, list) or not parties):
        raise ValueError("Unexpected register")
    generated = datetime.fromtimestamp(int(stamp[1]) / 1000, timezone.utc)
    now = datetime.now(timezone.utc)
    if generated > now or generated.astimezone(ZoneInfo("Australia/Sydney")).date() != published:
        raise ValueError("Register generation and publication dates do not agree")
    records, gaps = [], []
    for pos, party in enumerate(parties, 1):
        records.append((party, None))
        if not isinstance(party, dict):
            continue
        branches = party.get("branches", [])
        if not isinstance(branches, list):
            gaps.append(f"Party {pos} ({party_name(party) or 'unnamed'}) has unreadable branches")
            continue
        for branch in branches:
            records.append((branch, party))
            if isinstance(branch, dict) and branch.get("branches"):
                gaps.append(f"Unexpected nested branches at record {len(records)}")
    parsed, skipped, matches = [], [], []
    for pos, (row, parent) in enumerate(records, 1):
        try:
            parsed.append((pos, entry(row, parent, published)))
        except (ValueError, KeyError, TypeError):
            key = row.get("id") if isinstance(row, dict) else None
            skipped.append(dict(row=pos, id=key if type(key) is int else None,
                                name=party_name(row), reason="Invalid party fields"))
    counts = Counter(r["id"] for _, r in parsed)
    for pos, row in parsed:
        if counts[row["id"]] > 1:
            skipped.append(dict(row=pos, id=row["id"], name=row["name"], reason="Duplicate ID"))
        elif any(matches_name(query, value or "") for value in (row["name"], row["abbreviation"], row["parent"])):
            matches.append(row)
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=published.isoformat())
    meta.update(file_url=file_url, generated_utc=generated.isoformat(), parties=len(parties),
                branches_seen=len(records) - len(parties), total_listed=len(records),
                paging_complete=True, partial=bool(skipped or gaps), branch_warnings=gaps,
                skipped=skipped, skipped_count=len(skipped), matches=len(matches), query=query,
                warning="Snapshot over a year old. Current registration unknown."
                        if (now - generated).days > 365 else None)
    if not matches:
        if meta["partial"]:
            return error_envelope(6, "No verified match in partial register", meta)
        return error_envelope(2, "No match in the AEC register snapshot", meta)
    return result_envelope(matches, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="party name, parent or abbreviation substring")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not plain(args.search):
            raise InvalidInput("Enter a non-empty search term")
        return listing((args.search or "").strip())
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError) as exc:
        code, message = 6, f"Unexpected AEC register ({exc})"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" not in argv and m.get("skipped_count"):
        print("Skipped", m["skipped_count"], "of", m["total_listed"], "register entries", file=sys.stderr)
        for skip in m["skipped"]:
            print(skip, file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, LICENCE, URL, "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["matches"], "matches of", m["total_listed"], "records in one file,",
              m["parties"], "parties and", m["branches_seen"], "branches seen")
        if m["warning"]:
            print(m["warning"])
        for skip in m["branch_warnings"]:
            print("Partial register", skip)
        for r in data["results"]:
            print(r["name"], r["abbreviation"] or "no abbreviation listed", "registered", r["registered"],
                  "parliamentary party", "Yes" if r["parliamentary_party"] else "No", sep=" | ")
            if r["is_branch"]:
                print("Branch of", r["parent"] or "unknown parent")
            for key, title in (("registered_logo", "Registered logo"),
                               ("wishes_to_receive_election_funding", "Wishes to receive election funding")):
                if r[key] is not None:
                    print(title, "Yes" if r[key] else "No", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
