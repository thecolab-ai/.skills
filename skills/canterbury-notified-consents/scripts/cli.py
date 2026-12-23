#!/usr/bin/env python3
"""Read the Environment Canterbury index of publicly notified resource consents."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = "https://www.ecan.govt.nz/do-it-online/resource-consents/notifications-and-submissions"
OWNER = "Environment Canterbury"
RIGHTS = "© Environment Canterbury. Personal, informational and non-commercial use only."
STAGES = {
    "open": "Applications open for submissions",
    "hearings": "Applications being heard",
    "decisions": "Notified decisions",
    "court": "Applications at Environment Court",
}
NONE_OPEN = "There are currently no applications open for submission"
NOTE = ("Index date unknown. Stage labels can be stale. Deadlines, eligibility and current case status unknown. "
        "Hearing listings can include cases awaiting a hearing or decision. Older decisions are separate.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fold(text):
    return unicodedata.normalize("NFD", text.casefold()).replace("\u0304", "")


def links(fragment):
    return [urljoin(URL, html.unescape(href)) for href in re.findall(r'<a\b[^>]*?href="([^"]+)"', fragment)]


def read_group(key, body):
    # The archive link and appeal instructions are outside the application lists.
    lists = re.findall(r"<ul>(.*?)</ul>", body, re.S)
    if key == "open" and NONE_OPEN in clean(body):
        if "<li" in body or "<ul" in body or "<a " in body or clean(body).split(". ")[-1] != NONE_OPEN:
            raise ValueError("Conflicting submission list and empty notice")
        return {"stage": key, "heading": STAGES[key], "notice": NONE_OPEN, "applications": []}
    if len(lists) != 1 or body.count("<ul") != 1 or body.count("</ul>") != 1:
        raise ValueError(f"Missing or changed {key} list")
    items = re.findall(r"<li>(.*?)</li>", lists[0], re.S)
    if (not items or len(items) != body.count("<li") or len(items) != body.count("</li>")
            or re.sub(r"<li>.*?</li>", "", lists[0], flags=re.S).strip()):
        raise ValueError(f"Incomplete {key} entries")
    applications = []
    for item in items:
        targets = links(item)
        if (len(targets) != 1 or not re.fullmatch(re.escape(URL) + r"/[a-z0-9-]+", targets[0])
                or item.count("</a>") != 1 or not clean(item)):
            raise ValueError("Missing or unexpected application link or title")
        applications.append({"listing": clean(item), "url": targets[0]})
    extra = {"open": 0, "hearings": 0, "decisions": 1, "court": 1}
    if len(items) + extra[key] != body.count("<a ") or len(links(body)) != body.count("<a "):
        raise ValueError(f"Unexpected link count in {key}")
    if key == "decisions" and links(body)[0] != URL + "/notified-decisions":
        raise ValueError("Missing older decisions link")
    if key == "court" and not links(body)[-1].endswith("/applying-for-resource-consent/assessment-of-your-application"):
        raise ValueError("Changed court section")
    return {"stage": key, "heading": STAGES[key], "notice": None, "applications": applications}


def parse(page):
    if (page.count("</html>") != 1 or "\ufffd" in page or "Consent notifications, submissions and hearings</h1>" not in page
            or re.search(r"""rel=['"]next['"]|class="[^"]*pagin""", page, re.I)):
        raise ValueError("Unexpected or incomplete consent index")
    index, = re.findall(r"Current and past publicly notified consent applications</h2>(.*?)"
                        r'<h2 class="element__title">Related news</h2>', page, re.S)
    parts = re.split(r"<h3>(.*?)</h3>", index, flags=re.S)
    if parts[1::2] != list(STAGES.values()) or index.count("<h3") != len(STAGES):
        raise ValueError("Changed application stages")
    groups = [read_group(key, body) for key, body in zip(STAGES, parts[2::2])]
    urls = [a["url"] for g in groups for a in g["applications"]]
    if len(urls) != len(set(urls)):
        raise ValueError("Repeated listing link, stages may overlap")
    return groups


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--stage", choices=STAGES)
    parser.add_argument("--find", help="substring of the council listing")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold(args.find.strip()) if args.find is not None else ""
        if args.find is not None and not term:
            raise InputError("Supply a nonblank search phrase")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.ecan.govt.nz"}, timeout=15, max_bytes=1_000_000)
        groups = parse(page)
        selected = []
        for group in groups:
            if args.stage and args.stage != group["stage"]:
                continue
            entries = [a for a in group["applications"] if term in fold(a["listing"])]
            if entries or not term:
                selected.append(dict(group, applications=entries))
        if not selected:
            raise InputError("No matching listing in the selected index. Other applications unknown.")
        meta = provenance(URL, OWNER, licence=RIGHTS)
        meta.update(total=sum(len(g["applications"]) for g in groups), matched=sum(len(g["applications"]) for g in selected),
                    paging_complete=True, scope="Four index sections only", archive_url=URL + "/notified-decisions", note=NOTE)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify consent index: {exc}", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{RIGHTS}\n{meta['matched']} of {meta['total']} index entries · {NOTE}")
        for group in data["results"]:
            print(group["heading"])
            if group["notice"]:
                print(group["notice"])
            for entry in group["applications"]:
                print(f"  {entry['listing']}\n  {entry['url']}")
        print(f"Older decisions · {meta['archive_url']}\n{URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
