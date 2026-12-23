#!/usr/bin/env python3
"""Find New Zealand bird song and call recordings by DOC title."""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.doc.govt.nz"
SOURCE = ROOT + "/nature/native-animals/birds/bird-songs-and-calls/"
OWNER = "Department of Conservation (NZ)"
LICENCE = "Crown copyright, CC BY 4.0"
RECORD = re.compile(
    r'(?:<a id="kea-song"></a>)?<a [^>]*?\bhref="'
    r'(/globalassets/documents/conservation/native-animals/birds/bird-song/[\w-]+\.mp3)"[^>]*>'
    r'([^<]+?) \(MP3,? [\d,]+K?\)</a> *<br> *'
    r'(\d\d:(?:\d:)?[0-5]\d) (?:– *)?([^<]+)'
)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def words(text):
    folded = unicodedata.normalize("NFD", text.casefold()).replace("\u0304", "")
    return " ".join(re.findall(r"\w+", folded))


def recordings(page):
    _, _, body = page.partition('<a name="dawnchorus"></a>Dawn chorus</h2>')
    chorus, _, body = body.partition('<a name="birdsatoz"></a>Bird species&nbsp;</h2>')
    species, _, end = body.partition("<h2>More bird songs and calls</h2>")
    if not chorus or not species or "</main>" not in end or re.search(
            r"""rel=["']next|[?&]page=""", page, re.I):
        raise ValueError("Missing or paged bird song sections")
    rows = []
    for group, section in (("Dawn chorus", chorus), ("Bird species", species)):
        paragraphs = re.findall(r"<p>(.*?)</p>", section, re.S)
        if not paragraphs or len(paragraphs) != section.count("<p>"):
            raise ValueError("Incomplete recording section")
        for paragraph in paragraphs:
            match = RECORD.fullmatch(" ".join(html.unescape(paragraph).split()))
            if not match:
                raise ValueError("Unexpected recording link, duration or notes")
            path, title, duration, notes = match.groups()
            row = dict(section=group, title=title, duration_label=duration, notes=notes, mp3_url=ROOT + path)
            if duration.count(":") != 1:
                row["warning"] = "Unusual duration format. Actual length unknown."
            rows.append(row)
    if (len(rows) != len({row["mp3_url"] for row in rows})
            or len(rows) != page.lower().count(".mp3") or len(rows) != page.count("(MP3")
            or len(rows) != (chorus + species).count("href=")):
        raise ValueError("Missing, repeated or unrecognised recording")
    return rows


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="whole words in title, in order, ignoring case and macrons")
    parser.add_argument("--json", action="store_true")
    try:
        opts = parser.parse_args(args)
        query = words(opts.query or "")
        if opts.query is not None and not query:
            raise InputError("Supply a bird name or title phrase")
        data, _, final = nzfetch.fetch_bytes(SOURCE, timeout=12, max_bytes=1_000_000,
                                              allowed_hosts={"www.doc.govt.nz"}, expect_json=False)
        if final != SOURCE:
            raise ValueError("Bird song page moved")
        rows = recordings(data.decode("utf-8"))
        matches = [r for r in rows if not query or f" {query} " in f" {words(r['title'])} "]
        if not matches:
            raise InputError("No matching title on the DOC recordings page. Try another name.")
        meta = provenance(SOURCE, OWNER, licence=LICENCE)
        meta.update(paging_complete=True, page_total=len(rows), returned=len(matches),
                    source_date="Unknown. DOC gives no recording or page date.",
                    scope="Links and labels from the DOC page only. Audio files are not checked.")
        return result_envelope(matches, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(SOURCE, OWNER), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Invalid recording index: {exc}", provenance(SOURCE, OWNER))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {LICENCE} | {SOURCE} | retrieved {meta['retrieved_at']}")
        print(f"Source date {meta['source_date']} {meta['scope']}")
        print(f"{meta['returned']} of {meta['page_total']} recordings (one page), durations in mm:ss unless flagged")
        for r in data["results"]:
            print(f"\n{r['title']} | {r['duration_label']} | {r['notes']}")
            if "warning" in r:
                print(r["warning"])
            print(r["mp3_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
