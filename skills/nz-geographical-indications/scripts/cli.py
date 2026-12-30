#!/usr/bin/env python3
"""Read domestic IPONZ geographical indication register facts."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.iponz.govt.nz"
BASE = "https://" + HOST
PATH = "/get-ip/geographical-indications/register/"
SOURCE = BASE + PATH + "?location=nz"
MINIMUM_ENTRIES = 22
ENDURING_COUNT = 3
OWNER = "Intellectual Property Office of New Zealand"
RIGHTS = "Crown copyright. The IPONZ website reproduction permission excludes registers."
NOTE = ("NZ register listings only. No register-wide update date or conclusion about rights, "
        "boundaries or use of a name. Request a wine IP number for profile dates.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def day(value):
    return datetime.strptime(value, "%d %B %Y").date()


def register(page, today):
    if ('name="location" type="radio" value="nz" checked="checked"' not in page
            or page.count('id="gi-register-results"') != 1 or "</html>" not in page
            or re.search(r"""rel\s*=\s*['"]?next\b|[?&]start=|pagination|Load more""", page, re.I)):
        raise ValueError("Incomplete, unfiltered or paged NZ register")
    cards = re.findall(r'<article class="register-result-item status-2" data-sort="(\d+)">(.*?)</article>',
                       page, re.S)
    if (len(cards) != page.count('class="register-result-item')
            or len(cards) < MINIMUM_ENTRIES or sorted(int(i) for i, _ in cards) != list(range(1, len(cards) + 1))):
        raise ValueError("Register size, ordering or status changed")
    # Even a damaged card can identify a conflict with another listing.
    # A wine card normally has two links to the same profile.
    numbers, paths = Counter(), Counter()
    for _, card in cards:
        numbers.update(set(re.findall(r"IP Number: (\d+)", card)))
        paths.update(set(re.findall(r'href="([^"]+)"', card)))
    rows, skipped = [], []
    for pos, card in cards:
        try:
            row = parse_card(card, today)
            if numbers[row["ip_number"]] > 1 or paths[row["url"].removeprefix(BASE)] > 1:
                raise ValueError("Duplicate IP number or profile")
            rows.append(row)
        except ValueError as exc:
            title = re.search(r'<h3 class="title">(.*?)</h3>', card, re.S)
            number = re.search(r"IP Number: (\d+)", card)
            name = clean(title[1]) if title else ""
            skipped.append(dict(position=int(pos), name=name or f"Register entry {pos}",
                                ip_number=number[1] if number else None, reason=str(exc)))
    enduring = sum(r["kind"] == "Enduring" for r in rows)
    if not rows or not enduring <= ENDURING_COUNT <= enduring + len(skipped):
        raise ValueError("Duplicate or incomplete register")
    return rows, skipped


def parse_card(card, today):
    if "\ufffd" in card:
        raise ValueError("Damaged register text")
    name, = re.findall(r'<h3 class="title">(.*?)</h3>', card, re.S)
    status, = re.findall(r'<span class="register-status status-2">([^<]+)</span>', card)
    kind, region = [clean(tag) for tag in re.findall(r"<li>(.*?)</li>", card, re.S)[:2]]
    (path, number), = re.findall(r'<a href="([^"]+)">IP Number: (\d+)</a>', card)
    date_text, = re.findall(r'<span class="tag tag-other">Registered: ([^<]+)</span>', card)
    registered = day(date_text)
    if not clean(name) or registered > today:
        raise ValueError("Missing or future-dated registration")
    if kind == "Wine":
        if (status != "Registered" or not region.endswith(", New Zealand")
                or not re.fullmatch(PATH + r"[a-z0-9-]+/", path)
                or card.count(f'href="{path}"') != 2):
            raise ValueError("Unverified wine entry")
    elif (kind != "Enduring" or status != "Registered by statute" or region != "New Zealand"
          or path != PATH + "?IPNumber=" + number):
        raise ValueError("Unrecognised domestic registration")
    messages = re.findall(r'<div class="item-message">(.*?)</div>', card, re.S)
    count = None
    if messages:
        message, = messages
        match = re.fullmatch(r"Has ([1-9][0-9]*) local Geographical Indications? within it\.", clean(message))
        if not match or kind != "Wine":
            raise ValueError("Unrecognised local indication count")
        count = int(match[1])
    return dict(name=clean(name), kind=kind, region=region, ip_number=number, local_count=count,
                register_status=status, registered=registered.isoformat(), url=BASE + path)


def profile(page, row, today):
    headings = [clean(h) for h in re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)]
    if ("</html>" not in page or "\ufffd" in page or headings != [row["name"], row["name"] + " " + row["ip_number"]]):
        raise ValueError("Profile title or number mismatch")
    block, = re.findall(r'<div class="block-register-detail-key-information">(.*?)<!-- END key information block -->',
                        page, re.S)
    pairs = re.findall(r"<dt>([^<]+):</dt>\s*<dd>(.*?)</dd>", block.replace("<dt>Dates:</dt>", ""), re.S)
    expected = ["Status", "IP number", "Region", "Submission", "Filed", "Acceptance", "Registration", "Renewal due"]
    if [k for k, _ in pairs] != expected:
        raise ValueError("Key information fields changed")
    values = [clean(v) for _, v in pairs]
    submitted, filed, accepted, registered, renewal = map(day, values[3:])
    if (values[:3] != [row["register_status"], row["ip_number"], row["region"]]
            or registered.isoformat() != row["registered"] or not submitted <= filed <= accepted <= registered
            or registered > today or renewal < registered):
        raise ValueError("Inconsistent wine profile")
    result = dict(row, submitted=submitted.isoformat(), filed=filed.isoformat(),
                  accepted=accepted.isoformat(), renewal_due=renewal.isoformat())
    if row["local_count"] is not None:
        local, = re.findall(r'<ul class="block-gi-register-indicators-list">(.*?)</ul>', page, re.S)
        links = re.findall(r'<a href="(' + PATH + r'[a-z0-9-]+/)">([^<]+)</a>', local)
        names = [clean(name) for _, name in links]
        if (len(links) != row["local_count"] or len(re.findall(r"<li\b", local)) != len(links)
                or len(re.findall(r"<a\b", local)) != len(links) or len(set(names)) != len(links)
                or len({path for path, _ in links}) != len(links) or not all(names)):
            raise ValueError("Local indications disagree with register count")
        result["local_indications"] = names
    return result


def fetch_text(url, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **kwargs)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested URL or filters")
    return body.decode("utf-8")


def fetch(url):
    return fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    query = parser.add_mutually_exclusive_group()
    query.add_argument("--search", help="part of indication or region")
    query.add_argument("--ip", help="exact domestic IP number, including profile dates for wine")
    parser.add_argument("--kind", choices=("wine", "enduring"))
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(SOURCE, OWNER, licence=RIGHTS)

    try:
        args = parser.parse_args(argv)
        term = plain((args.search or "").strip())
        if args.search is not None and not term or args.ip is not None and not re.fullmatch(r"[0-9]+", args.ip):
            raise InputError("Supply a nonblank search or a numeric IP number")
        today = nztime.now().date()
        full, skipped = register(fetch(SOURCE), today)
        info = dict(meta(), listed=len(full) + len(skipped), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, latest_data=None, timezone="Pacific/Auckland")
        rows = [r for r in full if (not args.kind or r["kind"].lower() == args.kind)
                and (not args.ip or r["ip_number"] == args.ip)
                and (term in plain(r["name"]) or term in plain(r["region"]))]
        if not rows:
            if skipped:
                return error_envelope(6, "Cannot verify a match in partial NZ register", info)
            raise InputError("No matching NZ register listing")
        if args.ip and rows[0]["kind"] == "Wine":
            rows = [profile(fetch(rows[0]["url"]), rows[0], today)]
        note = NOTE
        if rows[0].get("renewal_due", today.isoformat()) < today.isoformat():
            note += " Listed renewal date has passed. Check current status with IPONZ."
        return result_envelope(rows, dict(info, total=len(rows), note=note))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify IPONZ register: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE, file=sys.stderr)
    else:
        info = data["meta"]
        print(OWNER, info["total"], "of", info["listed"], "NZ entries")
        print(RIGHTS, info["note"])
        if info["partial"]:
            print("Skipped", info["skipped_count"], ", ".join(s["name"] for s in info["skipped"]))
        for row in data["results"]:
            print(row["ip_number"], row["name"], row["kind"], row["region"], row["register_status"],
                  "Registered " + row["registered"], row["url"], sep=" | ")
            if row["local_count"] is not None:
                print("Local indications wholly or partly within area", row["local_count"],
                      ", ".join(row.get("local_indications", [])))
            if "renewal_due" in row:
                print("Submitted", row["submitted"], "Filed", row["filed"], "Accepted", row["accepted"],
                      "Renewal due", row["renewal_due"])
        print(SOURCE, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
