#!/usr/bin/env python3
"""Read Lower Hutt Camera House per-roll prices by film format."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.camerahouse.nz"
URL = "https://" + HOST + "/collections/film-developing"
HEADINGS = ["Film", "Process", "Standard scan", "High-res JPG", "TIFF", "Develop only"]
FORMATS = {"35mm": 5, "120": 3, "110": 2, "APS": 2}
NOTE = "Undated NZD per roll including GST. A dash means no price listed for that option."
WITHDRAWN = re.compile(r"<(?:s|strike|del)\b|line-through", re.I)
# HTML rel is a space-separated list of link types.
PAGING = re.compile(
    r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])"""
    r"""|\bhref\s*=\s*["']?[^"'<>\s]*[?&](?:amp;)?page=\d|>Next page<|>Load more<""", re.I
)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=20, max_bytes=900_000)
    target = urlsplit(final)
    source = urlsplit(url)
    if (target.scheme != source.scheme or target.hostname != source.hostname or target.query
            or target.path.removesuffix("/") != source.path.removesuffix("/")):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def film_format(value):
    name = plain(value)
    if name in {"disposable", "disposable camera", "disposables"}:
        return "disposable"
    return "35mm" if name == "35 mm" else name


def faq(page, question):
    matches = re.findall(r"<summary>" + re.escape(question) + r"</summary>(.*?)</details>", page, re.S)
    if len(matches) != 1 or WITHDRAWN.search(matches[0]) or "\ufffd" in matches[0]:
        return ""
    return clean(matches[0])


def scan_sizes(page):
    answer = faq(page, "What do the scans actually look like?")
    size = r"(\d+ × \d+ px)"
    labels = {"standard": "Standard is ", "35mm high resolution": "High resolution is ",
              "120 6×6": "6×6 is ", "120 6×9": "6×9 is "}
    sizes = {}
    for label, prefix in labels.items():
        suffix = " on 35mm" if label.startswith("35mm") else ""
        if label.startswith("120") and "On 120 it depends on the frame:" not in answer:
            continue
        found = re.findall(prefix + size + suffix, answer)
        if len(found) == 1:
            sizes[label] = found[0]
    return sizes


def price(value):
    if value == "—":
        return None
    if not re.fullmatch(r"\$[1-9][0-9]*(?:\.[0-9]{2})?", value):
        raise ValueError("unrecognised amount or qualifier")
    return value


def parse(page, skipped=None):
    if skipped is None:
        skipped = []
    if ("Camera House" not in page or "Lower Hutt" not in page or "</html>" not in page
            or PAGING.search(page)):
        raise ValueError("missing, changed or paged list")
    section, = re.findall(r"Developing prices, per roll</h2>(.*?)</details>", page, re.S)
    (head, body), = re.findall(
        r'<table class="pp-table">\s*<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>\s*</table>', section, re.S)
    labels = [clean(x) for x in re.findall(r'<th scope="col">(.*?)</th>', head, re.S)]
    if labels != HEADINGS or head.count("<th") != len(labels):
        raise ValueError("changed scan columns")
    records = re.findall(r"<tr\s*>(.*?)</tr>", body, re.S)
    if body.count("<tr") != len(records) or len(records) != sum(FORMATS.values()):
        raise ValueError("changed price list length")
    candidates = []
    for number, record in enumerate(records, 1):
        films = re.findall(r'<th scope="row">(.*?)</th>', record, re.S)
        film = clean(films[0]) if len(films) == 1 else ""
        cells = [clean(x) for x in re.findall(r"<td>(.*?)</td>", record, re.S)]
        process = cells[0] if cells and not cells[0].startswith("$") else ""
        label = f"{film} {process}".strip() or "unknown process"
        try:
            if (film not in FORMATS or not process or "\ufffd" in record or WITHDRAWN.search(record)
                    or len(cells) != len(labels)-1 or record.count("<td") != len(cells)
                    or clean(record) != " ".join([film] + cells)):
                raise ValueError("missing or unexpected price cell")
            values = {k: price(v) for k, v in zip(labels[2:], cells[1:])}
            if not any(values.values()):
                raise ValueError("no price for process")
        except ValueError:
            skipped.append(f"Row {number}: {label}")
            continue
        candidates.append((number, (film, plain(process)), dict(film=film, process=process, prices=values)))
    # With repeated processes there is no basis for choosing the first price.
    counts = Counter(key for _, key, _ in candidates)
    rows = []
    for number, key, row in candidates:
        if counts[key] > 1:
            skipped.append(f"Row {number}: {row['film']} {row['process']}")
        else:
            rows.append(row)
    if not rows or any(sum(r["film"] == film for r in rows) > count for film, count in FORMATS.items()):
        raise ValueError("changed film formats")
    (extras, note), = re.findall(r'<ul class="fd-extras">(.*?)</ul>\s*<p class="pt-note">(.*?)</p>', section, re.S)
    charges = [clean(x) for x in re.findall(r"<li\s*>(.*?)</li>", extras, re.S)]
    if (WITHDRAWN.search(extras + note) or "\ufffd" in extras + note or len(charges) != 2
            or not charges[0].startswith("Prints:") or not charges[1].startswith("Negatives, online orders:")
            or not all("$" in x for x in charges) or "Every price includes developing" not in clean(note)):
        raise ValueError("changed conditions or extra charges")
    return rows, charges, clean(note)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("film", type=film_format, choices=[s.casefold() for s in FORMATS] + ["disposable"])
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "Camera House NZ")

    try:
        args = parser.parse_args(argv)
        page = fetch_text(URL)
        skipped = []
        rows, charges, terms = parse(page, skipped)
        info = dict(meta(), total=len(rows) + len(skipped), partial=bool(skipped), skipped=skipped,
                    skipped_count=len(skipped), paging_complete=True, note=NOTE, conditions=terms, extras=charges,
                    scan_dimensions=scan_sizes(page))
        film = args.film
        if film == "disposable":
            answer = faq(page, "Can I just hand in or post a disposable camera?")
            confirmed = "its 35mm film, so its priced the same as a 35mm roll."
            intro = ("yes bring it in or post it to us, whole. "
                     "we open it in the darkroom and process the film inside. ")
            if plain(answer) not in {confirmed, intro + confirmed}:
                raise ValueError("disposable camera pricing unverified")
            film = "35mm"
            info["note"] += " Disposable cameras use 35mm roll pricing."
        matches = [r for r in rows if r["film"].casefold() == film]
        if not matches:
            return error_envelope(6, "No verified prices for this format. Skipped: " + ", ".join(skipped), info)
        return result_envelope(matches, dict(info, returned=len(matches)))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify film prices ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Camera House Lower Hutt", info["returned"], "of", info["total"])
        print(info["note"], info["conditions"])
        for row in data["results"]:
            print(row["film"], row["process"], "•", " | ".join(
                f"{name} {value or '—'}" for name, value in row["prices"].items()))
        if info["partial"]:
            print("Skipped", info["skipped_count"], *info["skipped"], sep=" | ")
        for label, size in info["scan_dimensions"].items():
            print(label, size)
        print(*info["extras"], sep="\n")
        print(URL, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
