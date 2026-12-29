#!/usr/bin/env python3
"""Read the weekly Radio One 91FM programme for Dunedin."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

URL = "https://www.r1.co.nz/programme"
OWNER = "Radio One 91FM"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(body, name):
    text, = re.findall(rf"<span class='{name}'>(.*?)</span>", body, re.S)
    value = " ".join(html.unescape(re.sub(r"<br\s*/?>", " ", text)).split())
    if (not value and name != "dj") or "\ufffd" in value or "<" in value:
        raise ValueError(f"Unknown {name} field")
    return value or None


def weekday(value):
    aliases = ("Rāhina", "Rātū", "Rāapa / Wenerei", "Rāpare", "Rāmere / Paraire", "Rāhoroi", "Rātapu / Hātare")
    for day, names in zip(DAYS, aliases):
        if plain(value) in {plain(n) for n in (day, day[:3], names, *names.split(" / "))}:
            return day
    return value


def parse(markup):
    source = markup
    markup = re.sub(r"<!--.*?-->|<(template|script|style)\b[^>]*>.*?</\1>", "", markup, flags=re.I | re.S)
    if re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)|[?&]page=""", markup, re.I):
        raise ValueError("Paged programme")
    month, = re.findall(r"<h3 class='whitetitle uppercase'>([^<]+)</h3>", markup)
    period = datetime.strptime(month, "%B %Y").strftime("%Y-%m")
    _, schedule = markup.split("<div id='programme'>")
    schedule, _ = schedule.split("<div id='footer'>")
    columns = re.split(r"<div class='day (?:alt)?'>", schedule)[1:]
    if len(columns) != 7:
        raise ValueError("Incomplete programme week")
    rows, skipped, notices = [], [], []
    for day, column in zip(DAYS, columns):
        if f"<a href='/programme/{day.lower()}'>{day}<" not in column:
            raise ValueError("Unexpected weekday heading")
        previous = None
        names = re.findall(r"<span class='maori'>(.*?)</span>", column, re.S)
        maori = html.unescape(re.sub("<[^>]+>", "", names[0])).strip() if names else None
        slots = re.findall(r"<a class='show'([^>]*)>(.*?)</a>", column, re.S)
        if not slots and not re.fullmatch(r"\s*</div>\s*", column.partition("</h3>")[2]):
            raise ValueError(f"Unverified empty programme for {day}")
        if (len(slots) != column.count("class='show'")
                or sum(b.count("class='time'") for _, b in slots) != column.count("class='time'")):
            raise ValueError(f"Missing slots for {day}")
        for index, (attrs, body) in enumerate(slots, 1):
            slug = re.search(rf"\shref='/programme/{day.lower()}/([A-Za-z0-9_-]+)'", attrs)
            title = slug[1] if slug else f"slot {index}"
            try:
                title = label(body, "title")
                if len(re.findall(r"\shref\s*=", attrs, re.I)) != 1:
                    raise ValueError("Missing or ambiguous programme link")
                path, = re.findall(r"\shref='([^']+)'", attrs)
                if not re.fullmatch(rf"/programme/{day.lower()}/[A-Za-z0-9_-]+", path):
                    raise ValueError("Unexpected programme link")
                start, end = [datetime.strptime(s, "%I:%M%p").strftime("%H:%M")
                              for s in label(body, "time").split(" to ")]
                if start == end:
                    raise ValueError("Unknown duration")
                presenter = label(body, "dj")
            except ValueError:
                skipped.append(f"{day} {title}")
                previous = None
                continue
            if previous and previous != start:
                notices.append(f"Gap or overlap on {day} between {previous} and {start}.")
            previous = end
            rows.append(dict(day=day, day_maori=maori, title=title, presenter=presenter,
                             start=start, end=end, ends_next_day=end < start,
                             url="https://www.r1.co.nz" + path))
    if not rows and (skipped or re.search(r"unavailable|unable to load|maintenance|class='show'", source, re.I)):
        raise ValueError("Unverified empty programme")
    if len(rows) + len(skipped) != schedule.count("class='show'") or len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Missing, unaccounted or duplicate shows")
    return period, rows, skipped, notices


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--day", choices=DAYS, type=weekday, help="English or Māori weekday, or Mon to Sun")
    parser.add_argument("--presenter", help="Part of a listed presenter name")
    parser.add_argument("--query", help="Part of a show title")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        term = plain(args.query)
        presenter = plain(args.presenter)
        if args.presenter is not None and not presenter:
            raise Invalid("Enter part of a presenter name")
        if args.query is not None and not term:
            raise Invalid("Enter part of a show title")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.r1.co.nz"}, timeout=12, max_bytes=500000)
        if final not in (URL, URL + "/"):
            raise ValueError("Unexpected programme redirect")
        markup = raw.decode("utf-8")
        period, rows, skipped, notices = parse(markup)
        matches = [r for r in rows if (not args.day or args.day == r["day"]) and term in plain(r["title"])
                   and presenter in plain(r["presenter"])]
        empty = [day for day in DAYS if not any(r["day"] == day for r in rows)
                 and not any(name.startswith(day + " ") for name in skipped)]
        if skipped:
            notices.append(f"Skipped {len(skipped)} slots: " + ", ".join(skipped) + ".")
            if not matches:
                raise ValueError("Matches unknown. " + notices[-1])
        if rows and not matches:
            raise Invalid(f"No matching slot in the programme labelled {period}")
        today = nztime.now().date()
        other_month = today.strftime("%Y-%m") != period
        note = "Month differs from current NZ month. " if other_month else ""
        note += ("Weekly grid only. Month label cannot verify freshness, live programming or holiday changes. "
                 "Unlisted hours unknown.")
        if notices:
            note += " " + " ".join(notices)
        if empty:
            note += " No shows listed for " + ", ".join(empty) + ". Programming unknown."
        meta = provenance(URL, OWNER, licence="Copyright Radio One. All rights reserved.", latest_data=period)
        meta.update(total=len(rows) + len(skipped), skipped=len(skipped), skipped_names=skipped,
                    returned=len(matches), paging_complete=True, as_of_nz=today.isoformat(),
                    timezone="Pacific/Auckland", other_month=other_month, warning=note)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Radio One programme: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{latest_data} | {timezone} | {returned} of {total} weekly slots".format(**meta))
        print(meta["warning"])
        for row in data["results"]:
            print(row["day"], row["start"], "to", row["end"], "(next day)" if row["ends_next_day"] else "",
                  row["title"], row["presenter"] or "(presenter unknown)", row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
