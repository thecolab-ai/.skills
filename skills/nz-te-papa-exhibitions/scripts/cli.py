#!/usr/bin/env python3
"""Read Te Papa's Wellington exhibition cards and public visitor information."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.tepapa.govt.nz/"
INDEX = ROOT + "visit/exhibitions"
OWNER = "Museum of New Zealand Te Papa Tongarewa"
TERMS = ROOT + "about/collections/all-te-papa-websites/copyright-and-terms-use"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    require(isinstance(value, str) and value.strip(), "Missing text")
    return value.strip()


def rich(node):
    """Preserve adjacent inline spans and separate paragraphs and price tiers."""
    kind = node["type"]
    if kind == "span":
        return node["value"]
    require(kind in {"root", "list", "listItem", "paragraph", "link", "itemLink"},
            "Unrecognised visitor information format")
    separator = "\n" if kind in {"root", "list", "listItem"} else ""
    return separator.join(rich(child) for child in node["children"])


def visitor_fields(record, detail=False):
    intro, = record["exhibitionIntroduction"]
    result = {"notice": text(intro["exhibitionStatus"])}
    for key in (("when", "where", "cost") if detail else ("when",)):
        result[key] = text(rich(intro[key]["value"]["document"]))
    if detail and "closed" in result["notice"].casefold():
        notes = []
        for block in intro["textContent"]["blocks"]:
            if block["__typename"] == "TranslationRecord" and block["language"] == "en":
                for paragraph in block["content"]["value"]["document"]["children"]:
                    if paragraph["type"] == "paragraph":
                        wording = rich(paragraph).strip()
                        if wording.casefold().startswith("note:"):
                            notes.append(wording)
        result["closure_note"] = "\n".join(notes) or None
    return result


def page(url, collection):
    document = nzfetch.fetch_text(url, allowed_hosts={"www.tepapa.govt.nz"},
                                  max_bytes=4_000_000, timeout=12)
    match = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', document, re.S)
    require(match and "</html>" in document and "\ufffd" not in document, "Incomplete Te Papa page")
    props = json.loads(match[1])["props"]["pageProps"]
    record, = props["bodySubscription"]["initialData"][collection]
    require(ROOT + record["slug"] == url, "Unexpected exhibition page")
    published = record["_publishedAt"]
    stamp = datetime.fromisoformat(published.replace("Z", "+00:00"))
    require(stamp.tzinfo and stamp <= datetime.now(timezone.utc), "Invalid page publication date")
    meta = provenance(url, OWNER, licence=TERMS, latest_data=published)
    return record, document, meta


def listings():
    record, document, meta = page(INDEX, "allSubLandingPages")
    grid, = [g for g in record["content"] if g["__typename"] == "CardGridRecord"
             and any(t["title"] == "Exhibitions at Te Papa" for t in g["titles"])]
    # Match the visible headings, including the museum's title overrides.
    section = document.split(">Exhibitions at Te Papa</span></h2>", 1)[1].split("<h2", 1)[0]
    headings = re.findall(r'<a [^>]*href="/([^"]+)"><h3[^>]*>(.*?)</h3></a>', section, re.S)
    require(headings and len(headings) == len(grid["cards"]) == section.count("<article")
            and not grid["callToAction"], "Incomplete or paginated exhibition grid")
    rows = []
    for (slug, heading), card in zip(headings, grid["cards"]):
        linked = card["linkToPage"]
        require(linked["__typename"] == "ExhibitionPageRecord" and slug == linked["slug"]
                and re.fullmatch(r"visit/exhibitions?/[a-z0-9-]+", slug), "Unexpected exhibition link")
        title = text(html.unescape(re.sub("<[^>]+>", "", heading)))
        rows.append(dict(title=title, id=slug.split("/")[-1], url=ROOT + slug, **visitor_fields(linked)))
    require(len({r["id"] for r in rows}) == len(rows), "Duplicate exhibition identifier")
    return rows, meta


def lookup(args):
    url = INDEX
    try:
        parser = Parser(description=__doc__)
        commands = parser.add_subparsers(required=True, dest="command")
        listing = commands.add_parser("list", help="Wellington exhibition cards")
        detail = commands.add_parser("show", help="visitor details for one listed ID")
        detail.add_argument("id")
        for command in (listing, detail):
            command.add_argument("--json", action="store_true")
        query = parser.parse_args(args)
        rows, meta = listings()
        if query.command == "show":
            entry = next((r for r in rows if r["id"] == query.id), None)
            if not entry:
                raise InputError("Unknown exhibition ID. Use list for published IDs.")
            url = entry["url"]
            record, _, detail_meta = page(url, "allExhibitionPages")
            info = visitor_fields(record, detail=True)
            require(all(info[k] == entry[k] for k in ("notice", "when")),
                    "Exhibition page and listing disagree on dates or notice")
            rows = [{**entry, **info}]
            detail_meta.update(index=meta, currency="NZD")
            meta = detail_meta
        meta.update(total=len(rows), complete=True, time_zone="Pacific/Auckland")
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        return error_envelope(6, f"Te Papa page changed or incomplete: {exc}", provenance(url, OWNER))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        for source in [meta] + ([meta["index"]] if "index" in meta else []):
            print(f"{OWNER} | {source['source_url']} | published {source['latest_data']} | retrieved {source['retrieved_at']}")
        print(f"{meta['total']} listed | Pacific/Auckland | exhibition charges in NZD")
        for row in data["results"]:
            print(f"\n{row['title']} [{row['id']}]\n{row['notice']} | {row['when']}\n{row['url']}")
            if "closure_note" in row:
                print(row["closure_note"] or "Closure timing unknown. Check the linked exhibition page.")
            if "cost" in row:
                print(row["where"], row["cost"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
