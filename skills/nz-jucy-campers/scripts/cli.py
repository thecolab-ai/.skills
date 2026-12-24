#!/usr/bin/env python3
"""Read the unfiltered New Zealand JUCY campervan comparison cards."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.jucy.com"
BASE = "https://" + HOST
URL = BASE + "/nz/en/campervans"
INDEX = BASE + "/sitemap.xml?site=nz&locale=en_NZ"
OWNER = "JUCY"
NOTE = ("Published labels only. Sleeps counts people, not seat belts. Unlisted equipment, "
        "vehicle certification, camping permission and fleet effective date unknown.")
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def edit_date(xml):
    root = ET.fromstring(xml)
    stamp, = [e.findtext("{*}lastmod") for e in root.findall("{*}url") if e.findtext("{*}loc") == URL]
    edited = datetime.fromisoformat((stamp or "").replace("Z", "+00:00"))
    if not edited.tzinfo or edited > datetime.now(timezone.utc):
        raise ValueError("Unzoned or future fleet page date")
    return stamp, (datetime.now(timezone.utc) - edited).days > 365


def withdrawn(tag, attrs):
    return (tag in {"s", "del", "strike", "template", "noscript"} or "hidden" in attrs
            or attrs.get("aria-hidden", "").lower() == "true"
            or {"hidden", "line-through", "invisible"} & set(attrs.get("class", "").split())
            or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|line-through", attrs.get("style", ""), re.I))


class Fleet(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.cards = []
        self.canonical = []
        self.counts = []
        self.blocks = 0
        self.finished = False

    def inside(self, role):
        return any(role in roles for _, roles in self.stack)

    def handle_starttag(self, tag, pairs):
        attrs = {k: v or "" for k, v in pairs}
        rel = attrs.get("rel", "").lower().split()
        if "next" in rel:
            raise ValueError("Unexpected pagination")
        if "canonical" in rel:
            self.canonical.append(attrs.get("href"))
        roles = set()
        if withdrawn(tag, attrs):
            roles.add("hidden")
        if attrs.get("data-element-type") == "FilteredFleetTypeCardsBlock":
            roles.add("fleet")
            self.blocks += 1
        if self.inside("fleet"):
            if tag == "article":
                if self.inside("card"):
                    raise ValueError("Overlapping cards")
                roles.add("card")
                self.cards.append(dict(name="", paths=set(), badges=[], bad=self.inside("hidden")))
            if self.inside("card") or "card" in roles:
                card = self.cards[-1]
                if "hidden" in roles:
                    card["bad"] = True
                if tag == "a":
                    roles.add("link")
                    card["paths"].add(attrs.get("href", ""))
                if attrs.get("role") == "button":
                    roles.add("features")
                if tag == "p" and self.inside("features"):
                    roles.add("badge")
                    card["badges"].append("")
            elif tag == "span":
                roles.add("span")
                self.label = ""
        if tag not in VOID:
            self.stack.append((tag, roles))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1][0] != tag:
            if not self.inside("card"):
                raise ValueError("Unbalanced fleet page")
            self.cards[-1]["bad"] = True
            while self.stack[-1][0] != tag:
                if self.stack[-1][0] == "article":
                    return
                self.stack.pop()
        if tag == "span" and "span" in self.stack[-1][1] and self.label.startswith("Showing"):
            self.counts.append(self.label)
        if tag == "html":
            self.finished = True
        self.stack.pop()

    def handle_data(self, data):
        if self.inside("card"):
            if self.inside("link"):
                self.cards[-1]["name"] += data
            elif self.inside("badge"):
                self.cards[-1]["badges"][-1] += data
            elif self.inside("features") and data.strip():
                self.cards[-1]["bad"] = True
        elif self.inside("span"):
            self.label += data

    def rows(self):
        size = len(self.cards)
        if (not self.finished or self.stack or self.canonical != [URL] or self.blocks != 1
                or self.counts != [f"Showing {size}/{size}"]):
            raise ValueError("Incomplete, paginated or unexpected fleet directory")
        names = Counter(c["name"] for c in self.cards)
        paths = Counter(p for c in self.cards for p in c["paths"])
        rows, skipped = [], []
        for pos, card in enumerate(self.cards, 1):
            name = card["name"].strip()
            path = next(iter(card["paths"]), "")
            model = re.fullmatch(r"(?:JUCY|Chill'd) ([1-9]) Berth ([A-Za-z ]+)", name)
            badges = [b.strip() for b in card["badges"]]
            if (card["bad"] or not model or names[name] != 1 or len(card["paths"]) != 1
                    or paths[path] != 1 or not re.fullmatch(r"/nz/en/campervans/[a-z0-9-]+", path)
                    or not path.endswith("-" + model[2].lower().replace(" ", "-"))
                    or len(badges) < 2 or len(set(badges)) != len(badges)
                    or not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 -]{1,60}", b) for b in badges)
                    or [b for b in badges if b.lower().startswith("sleeps")] != [f"Sleeps {model[1]}"]):
                skipped.append(dict(card=pos, model=name or None))
                continue
            rows.append(dict(model=name, sleeps_people=int(model[1]), listed_features=badges, model_url=BASE + path))
        if not rows:
            raise ValueError("No verifiable van cards")
        return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    try:
        parser.parse_args(argv)
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    url = INDEX
    try:
        stamp, old = edit_date(nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, same_page=True))
        url = URL
        fleet = Fleet()
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, same_page=True)
        empty_page.no_next_page(page)
        fleet.feed(page)
        fleet.close()
        rows, skipped = fleet.rows()
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify campervan listing: {exc}", provenance(url, OWNER))
    meta = provenance(URL, OWNER, latest_data=stamp)
    meta.update(date_source=INDEX, date_meaning="directory page edit", total=len(fleet.cards), returned=len(rows),
                paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, warning=NOTE)
    if old:
        meta["warning"] += " Directory last edited over 365 days ago."
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(meta["source_url"], meta["retrieved_at"], data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "edited", meta["latest_data"], "retrieved", meta["retrieved_at"])
        print(f'{meta["returned"]}/{meta["total"]} cards, single page.', meta["warning"])
        for item in meta["skipped"]:
            print("Partial, skipped card", item["card"], item["model"] or "unknown")
        for r in data["results"]:
            print(r["model"], ", ".join(r["listed_features"]), r["model_url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
