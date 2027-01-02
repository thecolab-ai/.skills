#!/usr/bin/env python3
"""Find published Wellington region water, wastewater and stormwater projects and their latest updates."""
import json
import re
import sys
from datetime import datetime

from answer import Changed, Invalid, Parser, choose, day, fold, main as run, need, nzfetch, page, positive, skips
from dom import blocks, inside, read, text
from nztime import NZ

HOST = "www.tiakiwai.co.nz"
SITE = "https://www.tiakiwai.co.nz"
INDEX = "https://www.tiakiwai.co.nz/water-networks/projects-2/projects"
SOURCE = {
    "source_url": INDEX,
    "publisher": "Tiaki Wai (formerly Wellington Water)",
    "licence": "© Tiaki Wai. Personal, informational or non-commercial use, with source and copyright acknowledged: "
               "https://www.tiakiwai.co.nz/about-us/who-we-are/terms-and-conditions",
}
SCOPE = ("Projects the operator has chosen to publish, not all its work. last_updated is when the project page was updated, not when work "
         "happened. The published stage can disagree with the dates or updates on the same page.")


def tidy(value):
    return " ".join(value.split())


def names(items, what):
    need(isinstance(items, list) and all(isinstance(item, dict) and isinstance(item.get("title"), str) for item in items), f"{what} is not a list of names")
    return [tidy(item["title"]) for item in items]


def project(row, today):
    title, path = row["title"], row["link"]
    need(isinstance(title, str) and title.strip(), "no title")
    need(isinstance(path, str) and re.fullmatch(r"/water-networks/projects-2/projects/[A-Za-z0-9._-]+", path), f"unexpected link {path!r}")
    updated = datetime.strptime(row["date"], "%d %B %y").date()
    need(updated <= today, f"update date {row['date']} is in the future")
    stages = names(row["status"], "stage")
    need(stages, "no stage")
    about = [tidy(row[key]) for key in ("intro", "description") if isinstance(row[key], str) and row[key].strip()]
    return {"project_id": path.rsplit("/", 1)[1], "title": tidy(title), "stage": ", ".join(stages), "types": names(row["type"], "type"),
            "suburbs": names(row["location"], "location"), "last_updated": updated.isoformat(), "summary": about[0] if about else None,
            "project_url": SITE + path}, " ".join(about)


def script_value(markup, name):
    found = [spot.end() for spot in re.finditer(rf"window\.{name}\s*=\s*", markup)]
    need(len(found) == 1, f"the page has no {name} list")
    return json.JSONDecoder().raw_decode(markup, found[0])[0]


def index(today):
    markup = nzfetch.fetch_text(INDEX, allowed_hosts={HOST}, timeout=30, same_page=True)
    data, choices = script_value(markup, "allProjects"), script_value(markup, "filterProps")
    need(isinstance(data, list), "the project list is not a list")
    need(data, "the project list is empty")
    good, skipped = [], []
    for number, row in enumerate(data, 1):
        try:
            good.append(project(row, today))
        except (ValueError, KeyError, TypeError) as exc:
            title = row.get("title") if isinstance(row, dict) else None
            skipped.append({"record": tidy(title) if isinstance(title, str) and title.strip() else f"project {number}",
                            "reason": f"missing {exc}" if isinstance(exc, KeyError) else str(exc)})
    if not good:
        raise Changed(f"none of the {len(data)} projects could be read, first: {skipped[0]['reason']}")
    options = {key: [tidy(item["name"]) for item in choices[field]]
               for key, field in (("stage", "ProjectStatuses"), ("type", "ProjectTypes"), ("suburb", "ProjectLocations"))}
    return sorted(good, key=lambda pair: pair[0]["last_updated"], reverse=True), skipped, options


def numeric_day(value, form):
    return datetime.strptime(value, form).date().isoformat()


def details(row, limit, notes):
    found = read(nzfetch.fetch_text(row["project_url"], allowed_hosts={HOST}, timeout=60, same_page=True), title=row["title"])
    dates = {"start date": None, "end date": None}
    for item in found.find(".c-project__overview-content-item"):
        label = fold(" ".join(text(node) for node in inside(item, cls="c-project__overview-content-item-label"))).rstrip(":")
        value = " ".join(text(node) for node in inside(item, cls="c-project__overview-content-item-value"))
        if label in dates and value:
            try:
                dates[label] = numeric_day(value, "%d/%m/%Y")
            except ValueError:
                dates[label] = value
                notes.append(f"The {label} is given as {value!r}, not as a full date.")
    updates, unread = [], 0
    for item in [node for node in found.find(".c-project__updates-wrapper") if node.get("data-update")]:
        try:
            heading, = inside(item, cls="c-project__updates-trigger-title")
            stamp, = inside(heading, cls="c-project__updates-date")
            published = numeric_day(text(stamp), "%d/%m/%y")
            updates.append({"date": published, "title": text(heading).replace(text(stamp), "", 1).strip(),
                            "text": [line for body in inside(item, cls="c-project__updates-item-content") for line in blocks(body)]})
        except ValueError:
            unread += 1
    if unread:
        notes.append(f"{unread} update(s) on the project page could not be read.")
    if not updates and not unread:
        need(not found.find(".c-project__updates-date"), "the updates on the project page could not be found")
        notes.append("The project page lists no updates.")
    updates.sort(key=lambda update: update["date"], reverse=True)
    if len(updates) > limit:
        notes.append(f"Showing the newest {limit} of {len(updates)} updates. Raise --updates for more.")
    return {**row, "start_date": dates["start date"], "end_date": dates["end date"], "updates_published": len(updates) + unread,
            "updates": updates[:limit]}, unread


def work(args):
    today = datetime.now(NZ).date()
    pairs, skipped, options = index(today)
    meta = {"latest_data": pairs[0][0]["last_updated"], "scope": SCOPE, "projects_in_list": len(pairs) + len(skipped), **skips(skipped), "notes": []}
    if args.command == "project":
        wanted = fold(args.name)
        found = ([row for row, _ in pairs if wanted in (fold(row["project_id"]), fold(row["title"]))]
                 or [row for row, _ in pairs if wanted in fold(row["title"])])
        if len(found) != 1:
            listed = "; ".join(f"{row['project_id']} ({row['title']})" for row in found or [row for row, _ in pairs])
            raise Invalid(f"{len(found)} projects match {args.name!r}. Use one project_id from: {listed}")
        row, unread = details(found[0], args.updates, meta["notes"])
        if unread:
            meta["partial"] = True
        meta["source_url"] = row["project_url"]
        meta["latest_data"] = row["last_updated"]
        return [row], meta
    rows = pairs
    if args.stage:
        stages = choose(args.stage, options["stage"] + [row["stage"] for row, _ in pairs], "Stage")
        rows = [pair for pair in rows if any(stage in pair[0]["stage"].split(", ") or stage == pair[0]["stage"] for stage in stages)]
    if args.type:
        types = choose(args.type, options["type"] + [name for row, _ in pairs for name in row["types"]], "Type")
        rows = [pair for pair in rows if set(types) & set(pair[0]["types"])]
    if args.since:
        rows = [pair for pair in rows if pair[0]["last_updated"] >= args.since.isoformat()]
    if args.place:
        wanted = fold(args.place)
        rows = [pair for pair in rows if any(wanted in fold(part) for part in (*pair[0]["suburbs"], pair[0]["title"], pair[1]))]
        untagged = sum(not row["suburbs"] for row, _ in pairs)
        meta["notes"].append(f"Matched on suburb tags, titles and descriptions. {untagged} projects have no suburb tag, so check nearby names too.")
        if not rows:
            meta["notes"].append(f"No published project names {args.place!r}. Suburbs the source lists: {'; '.join(options['suburb'])}")
    shown, counts = page([row for row, _ in rows], args.limit)
    return shown, {**meta, **counts}


def line(row):
    parts = [f"{row['title']} ({row['stage']}), page updated {row['last_updated']}",
             f"  Suburbs: {', '.join(row['suburbs']) or 'none tagged'}. Types: {', '.join(row['types']) or 'none given'}. ID: {row['project_id']}"]
    if row["summary"]:
        parts.append(f"  {row['summary']}")
    if "updates" in row:
        parts.append(f"  Start date: {row['start_date'] or 'not given'}. End date: {row['end_date'] or 'not given'}.")
        parts += [f"  {update['date']} {update['title']}: {' '.join(update['text'])}" for update in row["updates"]]
    return "\n".join([*parts, f"  {row['project_url']}"])


def parser():
    top = Parser(description=__doc__)
    sub = top.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("projects", help="published projects, most recently updated first")
    listing.add_argument("--place", help="suburb, street or other place named in a project, such as Newtown")
    listing.add_argument("--stage", help="Upcoming, In progress, Paused or Completed")
    listing.add_argument("--type", help="Renewals, Repairs, Improvements, New Builds, Upgrades or Investigations")
    listing.add_argument("--since", type=day, help="only pages updated on or after this date, YYYY-MM-DD")
    listing.add_argument("--limit", type=positive, default=20, help="most projects to return (default 20)")
    single = sub.add_parser("project", help="one project's dates and latest updates")
    single.add_argument("name", help="project_id from the list, or part of the title if only one matches")
    single.add_argument("--updates", type=positive, default=3, help="most updates to return (default 3)")
    for command in (listing, single):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def main(argv):
    return run(argv, parser(), work, line, SOURCE)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
