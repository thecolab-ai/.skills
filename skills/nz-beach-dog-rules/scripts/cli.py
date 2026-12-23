#!/usr/bin/env python3
"""Read one NZ council's beach dog rules by place."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "whangarei": ("Whangārei District Council", "https://www.wdc.govt.nz/Services/Dogs-Animals/Dog-areas/Dogs-on-beaches",
                  "Dogs on beaches"),
    "kapiti": ("Kāpiti Coast District Council",
               "https://www.kapiticoast.govt.nz/explore-kapiti/recreation/beaches/dogs-on-the-beach/",
               "Dogs on Kāpiti Coast beaches"),
    "tauranga": ("Tauranga City Council", "https://www.tauranga.govt.nz/services/animals/owning-a-dog/dog-exercising-areas",
                 "Where can I walk my dog?"),
}
WARNING = ("Partial text matches only. Rules can differ on adjacent sections of the same beach. "
           "Other rules, maps, exceptions, signs, temporary changes and current access unknown. "
           "No permission implied. Page update unknown unless dated.")
# Expected numbers of boundaries or time bands for each heading, in source order.
COUNTS = {"whangarei": [[1, 1, 2, 1, 1, 2, 1], [2, 1, 1, 3, 1, 1, 1, 1, 1, 3, 1]],
          "kapiti": [[2, 2, 2, 2, 2], [6, 1, 2, 1]]}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition):
    if not condition:
        raise ValueError("Incomplete rules")


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def fold(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if c.isalnum())


def blocks(body, level):
    parts = re.split(rf"<h{level}\b[^>]*>(.*?)</h{level}>", body, flags=re.S)
    return parts[0], [(text(h), b) for h, b in zip(parts[1::2], parts[2::2])]


def section(headings, name):
    index, = [i for i, (h, _) in enumerate(headings) if h == name]
    return index


def values(body, tag):
    items = [text(s) for s in re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", body, re.S)]
    require(len(items) == len(re.findall(rf"<{tag}\b", body)))
    return [s for s in items if s]


def item_list(body, count):
    ul, = re.findall(r"<ul\b[^>]*>(.*?)</ul>", body, re.S)
    entries = values(ul, "li")
    require(len(entries) == count and text(ul) == " ".join(entries))
    return entries


def whangarei(body):
    _, headings = blocks(body, 2)
    summer = section(headings, "Summer rules for dogs on beaches")
    off = section(headings, "Year-round off-leash beaches")
    ban = section(headings, "Coastal dog bans")
    end = section(headings, "Report it")
    season = values(headings[summer][1], "p")[0]
    require(summer + 1 == off and "20 December" in season and "31 January" in season
            and "9:00am" in season and "5:00pm" in season and "most beaches" in season)
    rows = []
    for group, stop, counts in zip([off, ban], [ban, end], COUNTS["whangarei"], strict=True):
        label, intro = headings[group]
        require(("off-leash year-round" if group == off else "dog bans year-round") in text(intro))
        for (area, part), count in zip(headings[group + 1:stop], counts, strict=True):
            part = part.split("Remember:", 1)[0]
            before = text(part.split("<ul", 1)[0])
            require(area and (not before if group == off else before.startswith("No dogs at all times")))
            rows.append(dict(section=label, area=area, condition=before or None, details=item_list(part, count)))
    return rows, [season, text(headings[ban][1])], None


def kapiti(body):
    stamp, = re.findall(r'<div class="pdate">Updated ([^<]+)</div>', body)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    require(updated <= datetime.now(NZ).date())
    _, headings = blocks(body, 2)
    rules = headings[section(headings, "Beach rules for dogs")][1]
    require("From the end of daylight saving to 30 November." in text(rules))
    summer = section(headings, "Summer beach zones")
    doc = section(headings, "Waikanae Scientific Reserve")
    require(doc == summer + 2 and headings[summer+1][0] == "Year-round off-lead beach areas")
    reserve = values(headings[doc][1], "p")[0]
    require("separate rules" in reserve)
    context = ["Winter season beach zones. From the end of daylight saving to 30 November.", reserve]
    rows = []
    for i, counts in enumerate(COUNTS["kapiti"]):
        label, part = headings[summer+i]
        intro, entries = blocks(part, 3)
        require(("1 December to the end of daylight saving" if not i else "unless otherwise signposted") in text(intro))
        context.append(text(intro))
        for (area, content), count in zip(entries, counts, strict=True):
            locations = values(content, "h4")
            details = item_list(content, count)
            if not i:
                require(len(locations) == 1 and locations[0].startswith("Location: ")
                        and re.fullmatch(r"(?:no dogs|on-lead)(?: –)? 10am–7pm", details[0])
                        and re.fullmatch(r"(?:on-lead|off-lead)(?: –)? 7pm–10am", details[1]))
            require(area and text(content) == " ".join(locations + details))
            rows.append(dict(section=label, area=area, condition=locations[0] if locations else None, details=details))
    return rows, context, updated.isoformat()


def tauranga(body):
    intro, headings = blocks(body, 3)
    require([h for h, _ in headings] == ["Rules about dogs on beaches", "On-leash parks, reserves and beaches"])
    context = values(intro, "p")
    require(len(context) == 1 and "accessways and boardwalks" in context[0])
    _, beach = blocks(headings[0][1], 4)
    require([h for h, _ in beach] == ["Mount Maunganui", "Marine Parade boardwalk", "Omanu and Papamoa"])
    rows = []
    for (area, part), count in zip(beach, [1, 1, 2], strict=True):
        details = values(part, "p")
        require(len(details) == count and " ".join(details) == text(part))
        rows.append(dict(section=headings[0][0], area=area, condition=None, details=details))
    leash, exceptions = blocks(headings[1][1], 4)
    require([h for h, _ in exceptions] == ["Dog-prohibited parks and reserves", "Disability assist dogs"])
    context.append("See separate Disability assist dogs section for exceptions.")
    condition, = values(leash, "p")
    items = item_list(leash, 3)
    require("on-leash" in condition and "Motiti Reserve" in items[-1]
            and re.search(r"\d+ December to \d+ February, \d+am-\d+pm", items[-1]))
    rows.append(dict(section=headings[1][0], area=headings[1][0], condition=condition, details=items))
    return rows, context, None


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES, type=lambda v: v.strip().casefold().replace("ā", "a"))
    parser.add_argument("place", help="distinctive place name, at least three letters")
    parser.add_argument("--json", action="store_true")
    owner, url, title = SOURCES["whangarei"]
    try:
        args = parser.parse_args(argv)
        owner, url, title = SOURCES[args.council]
        query = fold(args.place)
        if query.endswith("beach") and len(query) >= 8:
            query = query[:-5]
        if len(query) < 3 or not any(c.isalpha() for c in query):
            raise InputError("Supply a distinctive place name")
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=700_000)
        body = page[page.rfind("<h1"):]
        require(text(body.split("</h1>", 1)[0]) == title and body.count("</html>") == 1
                and "\ufffd" not in body and 'rel="next"' not in page)
        parse = {"whangarei": whangarei, "kapiti": kapiti, "tauranga": tauranga}[args.council]
        rows, context, stamp = parse(body)
        matches = [r for r in rows if any(query in fold(field) for field in
                   [r["area"], r["condition"] or "", *r["details"]])]
        if not matches:
            raise InputError("No matching section. Try a shorter place name. Access unknown.")
        if len(matches) > 5:
            raise InputError("More than five sections match. Narrow the place name.")
        meta = provenance(url, owner, latest_data=stamp, licence=f"© {owner}. Check reuse terms.")
        meta.update(latest_data=stamp, context=context, total=len(rows), returned=len(matches),
                    paging_complete=True, partial=True, warning=WARNING, timezone="Pacific/Auckland")
        return result_envelope(matches, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, IndexError):
        return error_envelope(6, "Unable to verify council beach wording. Access unknown.", provenance(url, owner))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["licence"], meta["source_url"], "retrieved", meta["retrieved_at"])
        print(f"{meta['returned']} of {meta['total']} sections · Pacific/Auckland · "
              f"page updated {meta['latest_data'] or 'unknown'}")
        print(WARNING)
        print(*meta["context"], sep="\n")
        for r in data["results"]:
            print(r["section"], "|", r["area"])
            if r["condition"]:
                print(r["condition"])
            for detail in r["details"]:
                print("-", detail)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
