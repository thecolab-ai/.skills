---
name: au-parliament-members
description: "Look up Australia's listed federal MP by House electorate or senators by state or territory, including party and roster entry date. Uses OpenAustralia's community directory, which can lag changes. Excludes contact details, election forecasts and address matching."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "OpenAustralia Foundation"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://data.openaustralia.org.au/members/"
  thecolab.allowed_domains: "data.openaustralia.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian federal MP and senator roster

Use the [OpenAustralia member files](https://data.openaustralia.org.au/members/)
to identify listed House members and senators. Python 3.10+ and public
network access suffice.

```bash
python3 skills/au-parliament-members/scripts/cli.py house Farrer --json
python3 skills/au-parliament-members/scripts/cli.py senate ACT
python3 skills/au-parliament-members/scripts/cli.py house "New England"
```

Supply an exact federal electorate name, ignoring case. For the Senate use a
full state or territory name (for example `senate "South Australia"`) or
`ACT`, `NSW`, `NT`, `QLD`, `SA`, `TAS`, `VIC` or `WA`. Preserve the source
party label. State and territory names use the spelling in the file.

Say **listed by OpenAustralia** and report the file date. This community
directory can lag resignations, appointments, by-elections and changes of
party. `entry_from` marks the start of this roster entry, which can reflect
a party change. Avoid inferring continuous service or a declaration date.

JSON uses `scripts/provenance.py`. The directory supplies `latest_data`,
the file modification date with no stated zone. Entry dates have no clock
time. Retrieval time is UTC. Totals cover usable open entries in the selected
chamber. Both files are unpaged.

Report `meta.warnings` whenever `meta.partial` is true. `meta.affected`
counts records with problems, including `meta.skipped` unusable or repeated
records. A missing entry reason appears as `unknown`. Fewer entries than
expected may mean a vacancy or missing data. A file over 90 days old may
be stale. In either case, report only what the file lists. If no entry
matches, representation is unknown. A Senate area with no listed seats
leaves coverage incomplete and exits 6. Unmatched House names on a
readable roster and invalid areas exit 2, blocked
requests 4, network failures 5 and invalid source data 6.
See [source checks](references/source-notes.md).

[OpenAustralia licensing](https://www.openaustralia.org.au/api/) places
its own roster data under [CC BY-SA 2.5](https://creativecommons.org/licenses/by-sa/2.5/).
Credit OpenAustralia Foundation, link the original directory, indicate
selection and reformatting, and share adaptations alike. The site requests
contact for commercial or large-scale API use. This skill reads public XML
downloads. The examples contain place names only.

No matching member with skipped roster rows exits 6. Representation remains unknown.
