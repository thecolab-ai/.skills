#!/usr/bin/env python3
"""Read one NZ council's noise complaint phone numbers and follow-up wording."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "hamilton": ("Hamilton City Council", "https://hamilton.govt.nz/do-it-online/report-it/make-a-noise-complaint/"),
    "tauranga": ("Tauranga City Council", "https://www.tauranga.govt.nz/services/noise-control"),
    "dunedin": ("Dunedin City Council", "https://www.dunedin.govt.nz/home-and-property/noise-control"),
    "palmerston-north": ("Palmerston North City Council", "https://www.pncc.govt.nz/Council/Regulations/Noise-control"),
    "whangarei": ("Whangārei District Council", "https://www.wdc.govt.nz/Community/Safer-communities/Noise-control"),
    "horowhenua": ("Horowhenua District Council", "https://www.horowhenua.govt.nz/Services/Home-Property/Noise-Control"),
}
WARNING = ("General noise complaints only. Selected council wording. Phone hours do not guarantee attendance. "
           "Current availability, applicability to particular noise types and actual response times unknown. "
           "Page revision unknown unless dated.")
PHONE = r"((?:0[34679]|\(0[34679]\)) \d{3} \d{4})"

NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s>]))""", re.I)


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


def require(condition):
    if not condition:
        raise ValueError("Unexpected noise control listing")


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def single(pattern, body):
    match, = re.findall(pattern, body)
    return match


def parse(council, page):
    clean = re.sub(r"<!--.*?-->|<(script|style|svg|template|s|strike|del)\b.*?</\1>", "", page, flags=re.S | re.I)
    section = clean[clean.rfind("<h1"):]
    expected = "Make a noise complaint" if council == "hamilton" else "Noise control"
    require(text(section.split("</h1>", 1)[0]).casefold() == expected.casefold()
            and section.count("</html>") == 1 and not NEXT_LINK.search(clean) and "\ufffd" not in section)
    body = text(section)
    stamp = None
    numbers = []
    skipped = []
    notes = []

    def add(label, number, after=None, pattern=PHONE):
        if not re.fullmatch(pattern, number):
            skipped.append(label)
            return
        if after is not None:
            # The displayed number and tel link must occur together after the
            # complaint prompt. Other sections can repeat the same number.
            digits = re.sub(r"\D", "", number)
            links = re.finditer(r'<a\b[^>]*\shref="tel:(\d+)"[^>]*>(.*?)</a>', section, re.S)
            if not any(link[1] == digits and text(link[2]) == number
                       and text(section[:link.start()]).endswith(after) for link in links):
                skipped.append(label)
                return
        numbers.append(dict(label=label, number=number))

    if council == "hamilton":
        hours, when, number = single(
            r"contact Noise Control (24 hours a day, seven days a week)\. "
            r"(So we can assess its level, contact us when the noise is happening\.) By phone " + PHONE, body)
        add("Noise Control", number, when + " By phone")
        notes.append(when)
        callback, window, exception = single(
            r"(Phone us back after \d+ minutes if the noise is still happening) "
            r"(For calls from \d+(?:am|pm) to \d+(?:am|pm)\.) The [^.]+\. "
            r"(If another household complains about the same noise within \d+ minutes of your call, "
            r"we investigate without you phoning us back\.) Step 2: Council", body)
        notes.extend([callback + ". " + window, exception])
        repeat = re.search(r"If the noise starts again, contact us and a noise control officer will revisit the address\.", body)
        if repeat:
            notes.append(repeat[0])
        raw = single(r"Last updated (\d+ \w+ \d{4}) Back to top", body)
        stamp = datetime.strptime(raw, "%d %B %Y").date()
    elif council == "tauranga":
        listing, handler, hours, rule = single(
            r"For Tauranga noise control issues call (.{1,100}?)\. "
            r"(Your complaint will be handled by a security company contracted to the Council\.) "
            r"This is a (24-hour service)\. (Council['’]s policy requires [^.]+before a noise control officer is dispatched\.)", body)
        direct, _, main = listing.partition("or call Council on")
        add("Noise control issues", direct.strip())
        add("Council", main.strip())
        notes.extend([rule, handler])
    elif council == "dunedin":
        hours, number = single(r"Dunedin City Council operates a (24/7) Noise Control service for general noise "
                               r"complaints\. Simply call " + PHONE + r"\.", body)
        add("Noise Control", number)
        notes.append(single(r"At times you may be asked to call back after \d+ minutes to confirm [^.]+\.", body))
        raw = single(r"Last updated: (\d+ \w+ \d{4}) \d{1,2}:\d{2}(?:am|pm)", body)
        stamp = datetime.strptime(raw, "%d %B %Y").date()
    elif council == "palmerston-north":
        hours, number = single(r"call our noise control line (any time, day or night)\. Phone: " + PHONE, body)
        add("Noise control line", number, "call our noise control line " + hours + ". Phone:")
        notes.append(single(r"We may ask you to call back \d+ minutes later to confirm [^.]+\.", body))
    elif council == "whangarei":
        # A second contact block and the footer repeat the numbers elsewhere.
        prompt = "report a noise issue. "
        block = single(re.escape(prompt) + r"(.*?) Report noise issues", body)
        local, _, freephone = block.partition("Freephone:")
        if local:
            number, hours = single(r"^Phone:\s*(.*?)\s*\((24 hours)\)$", local.strip())
        else:
            hours = single(r"If noise is bothering you, you can call us (any time, day or night)\.", body)
            number = ""
        add("Phone", number, prompt + "Phone:")
        add("Freephone", freephone.strip(), prompt + local + "Freephone:", r"0800 \d{3} \d{3}")
        notes.append(single(r"Our noise control officers [^.]+will investigate the complaint\.", body))
    else:
        hours, number = single(r"To lodge a complaint or to find out more information, please call Council "
                               r"anytime, (24/7), on " + PHONE + r" ?\.", body)
        add("Council", number, "please call Council anytime, 24/7, on")
        notes.append(single(r"If the noise continues you will need to ring back [^.]+\.", body))
        timing = re.search(r"You can complain about excessive noise at any time of day or night, "
                           r"but it is important to phone when the noise is occurring [^.]+\.", body)
        if timing:
            notes.append(timing[0])
    require(numbers and (stamp is None or stamp <= datetime.now(NZ).date()))
    row = dict(council=SOURCES[council][0], contacts=numbers, service_hours=hours, follow_up=notes)
    return stamp.isoformat() if stamp else None, row, skipped


def normalise(value):
    name = plain(value)
    for key, (owner, _) in SOURCES.items():
        full = plain(owner)
        district = full.removesuffix(" council")
        if name in (full, district, district.removesuffix(" city").removesuffix(" district")):
            return key
    return name.replace(" ", "-")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=normalise)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["hamilton"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        body, _, final = nzfetch.fetch_bytes(
            url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1_500_000, expect_json=False)
        expected, actual = urlsplit(url), urlsplit(final)
        if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
                or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
            raise ValueError("Redirect changed the source page")
        page = body.decode("utf-8")
        stamp, row, skipped = parse(args.council, page)
        meta = provenance(url, owner, licence=f"© {owner}. See source terms.")
        meta.update(latest_data=stamp, timezone="Pacific/Auckland", total=1, contact_count=len(row["contacts"]),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, warning=WARNING)
        return result_envelope([row], meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, IndexError):
        return error_envelope(6, "Cannot verify noise control contacts or conditions. Details unknown.", provenance(url, owner))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        row, = data["results"]
        print(meta["licence"], meta["source_url"], "retrieved", meta["retrieved_at"])
        print("Updated", meta["latest_data"] or "unknown", "· Pacific/Auckland ·", row["service_hours"])
        print(f"{meta['contact_count']} listed numbers · one page")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for entry in row["contacts"]:
            print(entry["label"], entry["number"])
        print(*row["follow_up"], WARNING, sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
