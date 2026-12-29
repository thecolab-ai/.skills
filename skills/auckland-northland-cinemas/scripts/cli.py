#!/usr/bin/env python3
"""Read Playing Now sessions at independent Auckland and Northland cinemas."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

CINEMAS = {
    "academy": ("www.academycinemas.co.nz", "Academy Cinemas, Auckland"),
    "bridgeway": ("www.bridgeway.co.nz", "Bridgeway Cinemas, Northcote Point"),
    "vic": ("www.thevic.co.nz", "The Vic, Devonport"),
    "cathay": ("www.cathaycinemas.co.nz", "Cathay Cinemas, Kerikeri"),
}
ZONE = "Pacific/Auckland"
WARNING = ("Only Playing Now listings. Update time unknown. Some sessions may have passed. "
           "A false sold-out flag does not confirm availability.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def title_key(value):
    words = re.sub(r"[:,!?()]", " ", value)
    return " ".join(re.sub(r"\band\b", "&", words).replace("&", " & ").split())


def credits(names):
    if not isinstance(names, list) or not names:
        return None
    try:
        return [label(name) for name in names]
    except ValueError:
        return None


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(value):
    if not isinstance(value, str) or not value.strip() or re.search(r"[\x00-\x1f\ufffd]", value):
        raise ValueError("Missing or damaged label")
    return value.strip()


def day(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(value).isoformat()


def parse_session(session):
    stamp = session["time"]
    if not re.fullmatch(r"(?:0?[1-9]|1[0-2]):[0-5][0-9](am|pm)", stamp):
        raise ValueError("Unexpected local time")
    hours, minutes = stamp[:-2].split(":")
    hour = int(hours) % 12 + (12 if stamp.endswith("pm") else 0)
    sold = session["isSoldOut"]
    attrs = session["attributes"]
    if not isinstance(sold, bool) or not isinstance(attrs, list):
        raise ValueError("Unknown screening flags")
    notes = [dict(label=label(a["shortName"]), description=label(a["description"])) for a in attrs]
    return dict(date=day(session["date"]), time=f"{hour:02}:{minutes}", sold_out=sold, notes=notes)


def parse(movies, host):
    if not isinstance(movies, list):
        raise ValueError("Missing Playing Now list")
    rows, skipped = [], []
    ids = Counter(s["_id"] for m in movies if isinstance(m, dict) and isinstance(m.get("sessionTimes"), list)
                  for s in m["sessionTimes"] if isinstance(s, dict) and isinstance(s.get("_id"), str))
    for i, movie in enumerate(movies, 1):
        name = f"Film {i}"
        try:
            name = label(movie["title"])
            slug = label(movie["url"])
            sessions = movie["sessionTimes"]
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", slug) or not isinstance(sessions, list) or not sessions:
                raise ValueError("Invalid movie link or sessions")
            minutes = movie["duration"]
            if not re.fullmatch("[1-9][0-9]{0,3}", minutes):
                raise ValueError("Invalid runtime")
            rating = movie["classification"]
            # The feeds nest another film object in director. Only use
            # credits from that object if it identifies the same film.
            directors = movie.get("director")
            if isinstance(directors, dict):
                directors = directors.get("director") if directors.get("url") == slug else None
            common = dict(title=name, film_url=f"https://{host}/movie/{slug}", minutes=int(minutes),
                          directors=credits(directors), cast=credits(movie.get("cast")),
                          classification=label(rating) if rating is not None else None)
        except (ValueError, KeyError, TypeError):
            skipped.append(name)
            continue
        for j, session in enumerate(sessions, 1):
            try:
                if ids[label(session["_id"])] != 1:
                    raise ValueError("Repeated session identifier")
                rows.append(dict(common, **parse_session(session)))
            except (ValueError, KeyError, TypeError):
                skipped.append(f"{name} (session {j})")
    if not rows:
        raise ValueError("No verifiable sessions")
    return sorted(rows, key=lambda r: (r["date"], r["time"], r["title"])), skipped


def today():
    return datetime.now(NZ).date().isoformat()


def fetch_json(url, host):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={host}, timeout=15, max_bytes=2_000_000,
                                         accept="application/json,*/*", expect_json=True)
    if final.split("#", 1)[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the requested page")
    return json.loads(body.decode("utf-8"))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("cinema", choices=CINEMAS)
    parser.add_argument("--date", help="Local date YYYY-MM-DD")
    parser.add_argument("--film", help="Case-insensitive title fragment")
    parser.add_argument("--json", action="store_true")
    url, owner = "https://www.bridgeway.co.nz/", "Auckland and Northland independent cinemas"
    try:
        args = parser.parse_args(argv)
        host, owner = CINEMAS[args.cinema]
        url = f"https://{host}/api/movie/playing-now"
        try:
            if args.date is not None:
                day(args.date)
            film = "" if args.film is None else plain(label(args.film))
            key = title_key(film)
            if args.film is not None and not film:
                raise Invalid("Supply a film name")
        except ValueError as exc:
            raise Invalid("Supply a valid YYYY-MM-DD date and a non-empty film name") from exc
        movies = fetch_json(url, host)
        rows, skipped = parse(movies, host)
        expired = rows[-1]["date"] < today()
        # Keep literal fragments, including punctuation. Only
        # expand word equivalents for queries that actually contain words.
        expand = bool(key and re.search(r"\w", film))
        matches = []
        for row in rows:
            title = plain(row["title"])
            if args.date and row["date"] != args.date:
                continue
            if film in title or (expand and key in title_key(title)):
                matches.append(row)
        meta = provenance(url, owner, latest_data=rows[-1]["date"])
        meta.update(timezone=ZONE, first_date=rows[0]["date"], returned=len(matches), total=len(rows),
                    films_listed=len(movies), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, warning=("All verified sessions have expired. " if expired else "") + WARNING)
        unscheduled = [m["title"] for m in movies if isinstance(m, dict) and m.get("sessionTimes") == []
                       and isinstance(m.get("title"), str) and m["title"].strip()]
        if unscheduled:
            meta["warning"] += " No sessions listed for " + ", ".join(unscheduled) + "."
        if not matches:
            return error_envelope(6 if skipped else 2, "No verified match in Playing Now. Other sessions unknown.", meta)
        return result_envelope(matches, meta)
    except (ValueError, TypeError, KeyError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Session times unknown. {exc}", provenance(url, owner),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**meta))
        if meta.get("partial"):
            print(f"Partial listing. Skipped {meta['skipped_count']}:", ", ".join(meta["skipped"]))
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            if meta["total"]:
                print("{returned} of {total} verified sessions | {films_listed} films listed | one page | "
                      "{first_date} to {latest_data} {timezone}".format(**meta))
            print(meta["warning"])
            seen = set()
            for row in data["results"]:
                print(row["date"], row["time"], row["title"], row["minutes"], "min",
                      row["classification"] or "rating unknown", "sold-out flag", row["sold_out"], row["film_url"])
                if row["film_url"] not in seen:
                    seen.add(row["film_url"])
                    for field in ("directors", "cast"):
                        if row[field]:
                            print(" ", field.capitalize(), ", ".join(row[field]))
                for note in row["notes"]:
                    print(" ", note["label"], note["description"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
