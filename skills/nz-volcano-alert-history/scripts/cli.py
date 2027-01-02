#!/usr/bin/env python3
"""Look up past volcanic alert levels and aviation colour codes at New Zealand volcanoes."""
from datetime import datetime, time, timedelta, timezone

from source import Invalid, Parser, fetch, iso_date, note_skipped, nzfetch, nztime, plain, rows, run

HOSTS = ("raw.githubusercontent.com",)
RAW = "https://raw.githubusercontent.com/GeoNet/data/main/"
PUBLISHER = "GeoNet (Earth Sciences New Zealand)"
LICENCE = ("Creative Commons Attribution 3.0 New Zealand. Acknowledge GeoNet and its sponsors. "
           "DOI 10.21420/we5s-1n52 (alert levels) and 10.21420/6408-6g82 (aviation colour codes)")
# name: (alert level file, aviation code file, other names). File spellings are GeoNet's own.
VOLCANOES = {
    "Auckland Volcanic Field": ("AucklandVolcanicField", "AucklandVolcanicFeild", ("auckland", "rangitoto")),
    "Kermadec Islands": ("KermadecIslands", "KermadecIslands", ("kermadec", "kermadecs", "raoul", "raoul island",
                                                                "rangitahua")),
    "Mayor Island (Tūhua)": ("MayorIsland", "TuhuaMayorIsland", ("mayor island", "tuhua", "tuhua mayor island")),
    "Ngauruhoe": ("Ngauruhoe", "Ngauruhoe", ()),
    "Northland": ("Northland", "Northland", ()),
    "Okataina": ("Okataina", "Okataina", ("tarawera", "okataina volcanic centre")),
    "Rotorua": ("Rotorua", "Rotorua", ()),
    "Ruapehu": ("Ruapehu", "Ruapehu", ()),
    "Taranaki": ("Taranaki", "TaranakiMaunga", ("taranaki maunga", "egmont")),
    "Taupō": ("Taupo", "Taupo", ("lake taupo", "taupo volcano")),
    "Tongariro": ("Tongariro", "Tongariro", ("te maari",)),
    "Whakaari/White Island": ("WhakaariWhiteIsland", "WhakaariWhiteIsland", ("whakaari", "white island")),
}
SERIES = {"alert": "volcanic alert level", "aviation": "aviation colour code"}
FOLDER = {"alert": "volcanic-alert-levels/VAL_", "aviation": "aviation-colour-codes/ACC_"}
COLUMNS = {"alert": ("PeriodStart UTC", "PeriodEnd UTC", "VAL", "VAL System Version", "Description",
                     "PeriodStart LocalTime"),
           "aviation": ("PeriodStart UTC", "PeriodEnd UTC", "ACC")}
VAL_URL = "https://raw.githubusercontent.com/GeoNet/data/main/volcanic-alert-levels/VAL_WhakaariWhiteIsland.csv"
LIST_READ = "2026-12-30T07:16:35Z"
MIDDAY_NOTE = "GeoNet writes midday when only the date of an old change is known (time_may_be_placeholder)."
OPEN_NOTE = ("A period without an end was still in force when GeoNet last edited the file, which happens only when a "
             "level changes. Use geonet-nz for the level right now.")
SYSTEM_NOTE = "Alert levels before July 2014 used older systems. The same number can mean something different."


def today():
    return nztime.now().date()


def find(name):
    wanted = plain(name)
    for prefix in ("mount ", "mt ", "mt. "):
        wanted = wanted.removeprefix(prefix)
    for volcano, (_, _, others) in VOLCANOES.items():
        if wanted == plain(volcano) or wanted in others or wanted == plain(volcano.partition("/")[0].partition(" (")[0]):
            return volcano
    raise Invalid(f"unknown volcano {name!r}. GeoNet's files cover: " + ", ".join(VOLCANOES))


def instant(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def local(when):
    return when.astimezone(nztime.NZ).isoformat(timespec="minutes")


def reader(volcano, series, url):
    def read(row):
        start = instant(row["PeriodStart UTC"])
        ends = None if row["PeriodEnd UTC"].startswith("9999") else instant(row["PeriodEnd UTC"])
        if ends and ends < start:
            raise ValueError("period ends before it starts")
        if start.astimezone(nztime.NZ).date() > today():
            raise ValueError("dated in the future")
        record = {"volcano": volcano, "series": SERIES[series], "period_start_nz": local(start),
                  "period_end_nz": local(ends) if ends else None, "period_start_utc": row["PeriodStart UTC"],
                  "period_end_utc": row["PeriodEnd UTC"] if ends else None}
        if series == "alert":
            level, system = int(row["VAL"]), int(row["VAL System Version"])
            if not 0 <= level <= 5 or not row["Description"].strip():
                raise ValueError("unknown alert level")
            record.update(level=level, description=row["Description"].strip(), system_version=system,
                          time_may_be_placeholder=" 12:00:00 " in row["PeriodStart LocalTime"])
        else:
            if row["ACC"] not in ("Green", "Yellow", "Orange", "Red"):
                raise ValueError(f"unknown colour {row['ACC']!r}")
            record["colour"] = row["ACC"]
        record["source_url"] = url
        return record
    return read


def load(volcano, series):
    url = RAW + FOLDER[series] + VOLCANOES[volcano][series == "aviation"] + ".csv"
    good, skipped = rows(fetch(url, HOSTS), COLUMNS[series], reader(volcano, series, url))
    unique = [r for i, r in enumerate(good) if r not in good[:i]]
    unique.sort(key=lambda r: r["period_start_utc"])
    return unique, [f"{SERIES[series]} {s}" for s in skipped]


def gaps(periods):
    """Stretches of more than a second that no period covers."""
    for before, after in zip(periods, periods[1:]):
        if before["period_end_utc"] and instant(after["period_start_utc"]) - instant(before["period_end_utc"]) \
                > timedelta(seconds=1):
            yield before["period_end_utc"], after["period_start_utc"]


def answer(args):
    if args.command == "volcanoes":
        return ([{"volcano": name, "also_known_as": list(others)} for name, (_, _, others) in VOLCANOES.items()],
                {"partial": False, "retrieved_at": LIST_READ, "notes": ["Built-in list of the files GeoNet had on 2026-12-30. No request was made."]})
    volcano = find(args.volcano)
    if args.command == "on":
        first = last = args.date
        if first > today():
            raise Invalid(f"{first} is in the future. This skill has past levels only")
    else:
        first, last = args.start, args.end
        if first and last and first > last:
            raise Invalid("--from is after --to")
        if first and first > today():
            raise Invalid("--from is in the future")
    wanted = [args.series] if args.series != "both" else ["alert", "aviation"]
    results, skipped, failed, notes, newest = [], [], [], [], []
    for series in wanted:
        try:
            periods, left_out = load(volcano, series)
        except nzfetch.FetchError as exc:
            failed.append((series, exc))
            continue
        skipped += left_out
        newest.append(periods[-1]["period_start_utc"])
        begin = datetime.combine(first, time(), nztime.NZ).astimezone(timezone.utc) if first else None
        until = datetime.combine(last + timedelta(days=1), time(), nztime.NZ).astimezone(timezone.utc) if last else None
        results += [r for r in periods if (not until or instant(r["period_start_utc"]) < until)
                    and (not begin or not r["period_end_utc"] or instant(r["period_end_utc"]) >= begin)]
        if begin is None or begin < instant(periods[0]["period_start_utc"]):
            notes.append(f"GeoNet's {SERIES[series]} record for {volcano} starts on {periods[0]['period_start_nz'][:10]}.")
        for start, end in gaps(periods):
            if (not until or instant(start) < until) and (not begin or instant(end) >= begin):
                notes.append(f"GeoNet's file has no {SERIES[series]} between "
                             f"{local(instant(start))} and {local(instant(end))}.")
    if len(failed) == len(wanted):
        raise failed[0][1]
    meta = {"source_url": results[0]["source_url"] if results else RAW + FOLDER[wanted[0]]
            + VOLCANOES[volcano][wanted[0] == "aviation"] + ".csv", "latest_data": max(newest),
            "latest_data_meaning": "newest recorded change for this volcano"}
    note_skipped(meta, skipped)
    if failed:
        meta.update(partial=True, unavailable=[SERIES[s] for s, _ in failed])
        notes.insert(0, "PARTIAL: could not read the " + "; ".join(f"{SERIES[s]} file: {e}" for s, e in failed))
    if any(r["period_end_utc"] is None for r in results):
        notes.append(OPEN_NOTE)
    if any(r.get("time_may_be_placeholder") for r in results):
        notes.append(MIDDAY_NOTE)
    if any(r.get("system_version", 3) < 3 for r in results):
        notes.append(SYSTEM_NOTE)
    meta.update(volcano=volcano, total=len(results), notes=notes)
    return results, meta


def show(args, results, meta):
    if args.command == "volcanoes":
        for r in results:
            print(r["volcano"] + (f"  (also {', '.join(r['also_known_as'])})" if r["also_known_as"] else ""))
        return
    for r in results:
        value = (f"alert level {r['level']}: {r['description']} (system {r['system_version']})" if "level" in r
                 else f"aviation colour code {r['colour']}")
        print(f"{r['volcano']}  {r['period_start_nz']} to {r['period_end_nz'] or 'open'}  {value}")
    others = sorted({r["source_url"] for r in results} - {meta["source_url"]})
    if others:
        print("Also from:", ", ".join(others))
    if not results:
        print("No recorded period covers that date.")


def build():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    names = sub.add_parser("volcanoes", help="volcano names this skill knows")
    on = sub.add_parser("on", help="levels in force on one New Zealand date")
    history = sub.add_parser("history", help="every recorded period, oldest first")
    for command in (on, history):
        command.add_argument("volcano", help="for example Whakaari or Ruapehu")
        command.add_argument("--series", choices=("alert", "aviation", "both"), default="both")
    on.add_argument("date", type=iso_date, help="YYYY-MM-DD, New Zealand date")
    history.add_argument("--from", dest="start", type=iso_date, help="first New Zealand date, YYYY-MM-DD")
    history.add_argument("--to", dest="end", type=iso_date, help="last New Zealand date, YYYY-MM-DD")
    for command in (names, on, history):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv=None):
    return run(argv, build(), answer, show, VAL_URL, PUBLISHER, LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
