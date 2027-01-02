---
name: cairns-cruise-ships
description: "Look up planned Cairns Seaport cruise ship arrivals and departures in Queensland, Australia, by ship name or month in the dated Ports North schedule. No live berths, confirmed operations or passenger check-in times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "cairns"
  thecolab.category: "transport"
  thecolab.source_owner: "Ports North"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://portsnorth-web.s3.ap-southeast-2.amazonaws.com/CruiseSchedule.pdf"
  thecolab.allowed_domains: "portsnorth-web.s3.ap-southeast-2.amazonaws.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Cairns cruise ship schedule

Read the dated [Ports North Cairns Seaport PDF](https://portsnorth-web.s3.ap-southeast-2.amazonaws.com/CruiseSchedule.pdf).
Use this for **published plans only**. The report may be months old. It cannot
confirm a sailing, actual movement, terminal, berth or boarding time.

```bash
python3 skills/cairns-cruise-ships/scripts/cli.py --month 2027-10
python3 skills/cairns-cruise-ships/scripts/cli.py --ship "Azamara Pursuit" --json
```

Omit both filters to list all calls. Combine a case-insensitive vessel name
fragment and arrival month (YYYY-MM) to narrow the results. Only Cairns
Seaport is included. This excludes separate regional port schedules.

- Cite the PDF page, annual call number, vessel, printed weekday, arrival and
  departure. Preserve any `issues` about date or time conflicts. Do not repair
  a date or infer a stay length. Where printed, give the agent, ports from
  and to, length overall in metres and passenger and crew capacities. Blank
  cells are unknown. Capacities do not indicate actual numbers aboard.
- Include the report footer timestamp (`meta.latest_data`), its age in days,
  UTC retrieval time and warning. Queensland local time (AEST, UTC+10) is
  assumed for the schedule and footer. Neither specifies a time zone.
- `total` counts verified calls across all pages, `returned` counts matches.
  When `partial` is true, report any missing years, skipped calls and
  withheld details from the warning. Calls with a verified timetable but
  unreadable extra columns still count towards the total.
  No match means unknown service. The [operator's schedule page](https://www.portsnorth.com.au/marine-tourism/cruise-ship-schedules/)
  can rate-limit access. This lookup uses the public PDF directly. Whether
  another version has been posted on the website is unknown.

## Reuse

[Ports North](https://www.portsnorth.com.au/) claims copyright. No open
licence or commercial reuse grant found. Public read-only download with no
account. See [source notes](references/source-notes.md).
