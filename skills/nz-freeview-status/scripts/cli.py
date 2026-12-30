#!/usr/bin/env python3
"""Read Freeview New Zealand's posted network status for private reference."""
import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

URL = "https://freeviewnz.tv/network-status/"
HOST = "freeviewnz.tv"
SERVICES = {"uhf": "UHF", "satellite": "Satellite", "streaming": "Streaming", "epg": "EPG"}
NOTE = ("Undated Freeview page. Notices may include past incidents. Actual service at any "
        "location and the age of each label are unknown. Keep each label with its notices.")
RIGHTS = "© Freeview Limited. Private use only. No redistribution. https://freeviewnz.tv/terms/"


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def visible(node):
    if any(n.tag in {"s", "strike", "del", "script", "style", "img", "iframe", "template"}
           or "hidden" in n.attrib or n.get("aria-hidden") == "true"
           or re.search(r"line-through|display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)",
                        n.get("style", ""), re.I)
           for n in node.iter()):
        raise ValueError("unverified formatting")
    for br in node.iter("br"):
        br.text = " "
    value = " ".join("".join(node.itertext()).split())
    if not value or "\ufffd" in value:
        raise ValueError("missing or unreadable text")
    return value


def label(button, service):
    title, = button.findall("./div[@class='tab-title']")
    status, = button.findall("./div[@class='tab-status']")
    if visible(title) != SERVICES[service] or button.get("onclick") != f"openTab('{service}')":
        raise ValueError("mismatched tab")
    return visible(status)


def notices(body):
    # A matched pair of status buttons can still supply a label without any notices.
    if (body.attrib == {"class": "rich-text"} and not (body.text or "").strip()
            and all(child.tag in ("ul", "ol") and not child.attrib and not len(child)
                    and not (child.text or "").strip() and not (child.tail or "").strip() for child in body)):
        return []
    lines = []
    for group in body:
        if group.tag in ("ul", "ol") and all(item.tag == "li" for item in group):
            lines.extend(visible(item) for item in group)
        elif group.tag in ("p", "h2", "h3", "h4"):
            lines.append(visible(group))
        elif group.tag != "hr":
            raise ValueError("unexpected notice format")
    # Ensure no detail text was silently lost between paragraphs or list items.
    if not lines or "".join(visible(body).split()) != "".join("".join(lines).split()):
        raise ValueError("incomplete notice")
    return lines


def parse(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("<title>Network Status | Freeview</title>" not in page or "</html>" not in page
            or re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=|\bpagination\b|load more""", page, re.I)):
        raise ValueError("unexpected or incomplete status page")
    main = empty_page.read(page)
    for line in main.lines(certain=True, skip=lambda node: node.tag == "button" or "rich-text" in node.classes()):
        if (empty_page.FAILURE.search(line) or empty_page.PENDING.search(line)
                or line.casefold() == "maintenance"):
            raise ValueError("Freeview network status page reports a loading problem")
    block, = re.findall(r'(<div class="js block-template-network-tabs">.*?)</main>', page, re.S)
    # This fragment otherwise uses balanced elements. Normalize HTML void tags and spaces.
    block = re.sub(r"<(hr|br)\s*>", r"<\1/>", block.replace("&nbsp;", " "))
    root = ET.fromstring(block)
    tabs = root.findall(".//div[@class='tab']/button")
    panels = root.findall(".//div[@class='tab-content']")
    if (any(b.get("id") not in {s + "Btn" for s in SERVICES} for b in tabs)
            or any(p.get("id") not in SERVICES for p in panels)):
        raise ValueError("unknown service on network page")
    rows, skipped = [], []
    for key, name in SERVICES.items():
        try:
            tab, = [b for b in tabs if b.get("id") == key + "Btn"]
            panel, = [p for p in panels if p.get("id") == key]
            mobile, = panel.findall("./button")
            body, = panel.findall("./div[@class='rich-text']")
            state = label(tab, key)
            if state != label(mobile, key):
                raise ValueError("conflicting summary labels")
            rows.append(dict(service=name, label=state, notices=notices(body)))
        except ValueError as exc:
            skipped.append(f"{name}: {exc}")
    if not rows:
        raise ValueError("no verified service panels")
    return rows, skipped


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=450_000,
                                        expect_json=False)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--service", type=str.lower, choices=SERVICES, help="default all services")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Freeview Limited", licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        page = fetch(URL)
        meta = provenance(URL, "Freeview Limited", licence=RIGHTS)
        rows, skipped = parse(page)
        selected = [r for r in rows if not args.service or SERVICES[args.service] == r["service"]]
        meta.update(latest_data=None, total=len(SERVICES), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, note=NOTE)
        if not selected:
            raise ValueError("requested service unknown. " + " ".join(skipped))
        blank = [r["service"] for r in selected if not r["notices"]]
        if blank:
            meta["partial"] = True
            meta["note"] += " Label only, no notices listed for " + ", ".join(blank) + ". Reception unknown."
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify Freeview status: {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("Freeview Limited", URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "services.", m["note"])
        for skipped in m["skipped"]:
            print("Partial. Skipped", skipped)
        for row in data["results"]:
            print(row["service"], "—", row["label"])
            for line in row["notices"]:
                print(" ", line)
        print(RIGHTS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
