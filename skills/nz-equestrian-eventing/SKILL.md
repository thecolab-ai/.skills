---
name: nz-equestrian-eventing
description: "Search New Zealand ESNZ eventing competition dates, venues, class labels, schedule links and postponement notes in the 2026–27 calendar table. Excludes dressage and jumping calendars, results, entries and live confirmation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Equestrian Sports New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.nzequestrian.org.nz/disciplines/eventing/competition/calendar/"
  thecolab.allowed_domains: "www.nzequestrian.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ESNZ eventing calendar

Read the [Equestrian Sports New Zealand calendar](https://www.nzequestrian.org.nz/disciplines/eventing/competition/calendar/)
from the repository root.

```bash
python3 skills/nz-equestrian-eventing/scripts/cli.py --month 2027-04 --search Canterbury --json
python3 skills/nz-equestrian-eventing/scripts/cli.py --search Northland
python3 skills/nz-equestrian-eventing/scripts/cli.py --search 'Donovan Park' --json
python3 skills/nz-equestrian-eventing/scripts/cli.py --search 'Development Camp'
```

Omit filters for the season table. Search part of an area/event, venue,
format, level or note, ignoring case, macrons, apostrophes and dash variants.
Searches also recognise QE II as QEII, Horse Feeds as Horsefeeds and
“and” as “&”. `--month` selects a printed heading from May 2026 through
May 2027. Events spanning months can appear under a single heading.
Dates follow Pacific/Auckland time.

**Quote the month heading, day label, note and any date warning together.**
Never resolve an ambiguous date like 31-1 under November. A schedule
link can remain after cancellation. Missing details or notes leave
event status unknown. The introductory camp text can conflict with the
table. Preserve table postponements. This search excludes the introduction,
printable calendar and linked files. It cannot confirm entries or results.

JSON reports the table row count, returned count, source URL and UTC
retrieval time. `meta.printable_url` links to the printable version where
listed. Its contents are unverified. Check `meta.skipped` and `meta.warning`
for omitted rows. `meta.latest_data` is the last month with a readable row.
Publication date is unknown. Historical seasons carry a warning.
Unmatched or invalid filters exit 2, access and network failures 4 or 5,
changed tables 6.

© Equestrian Sports New Zealand. The [site disclaimer](https://www.nzequestrian.org.nz/disciplines/eventing/competition/calendar/)
disclaims liability for use or interpretation. No open reuse licence found.
Credit ESNZ and link to the calendar. See [source notes](references/source-notes.md).

A table with no verifiable events, a selected blank month, or missing month headings exits 6. Event status remains unknown.
