---
name: melbourne-rail-works
description: "Find planned train disruptions and replacement buses in Melbourne, Victoria, Australia by metropolitan line group. Reads Transport Victoria weekly service changes and forecast tables. Excludes real-time delays, regional lines and journey planning."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "transport"
  thecolab.source_owner: "State of Victoria (Department of Transport and Planning)"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://transport.vic.gov.au/plan-a-journey/planned-works"
  thecolab.allowed_domains: "transport.vic.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne planned rail works

Read a metropolitan group from [Transport Victoria planned works](https://transport.vic.gov.au/plan-a-journey/planned-works). Run from this skill folder.

```bash
python3 scripts/cli.py Werribee
python3 scripts/cli.py "Glen Waverley" --json
python3 scripts/cli.py Sunbury --json
```

Choose one name, ignoring case. A trailing “Line” is optional. Each request reads the whole group.

- Cranbourne, Pakenham, Sunbury
- Frankston, Stony Point
- Lilydale, Belgrave, Alamein, Glen Waverley
- Mernda, Hurstbridge
- Sandringham
- Werribee, Williamstown

Keep the heading, passenger labels, dates, source links and page notes together. A group can include works affecting only one line. Station notices may appear alongside a table reporting no planned disruptions. Live delays, exact hours, all-day coverage, regional services and trip planning are outside scope.

Totals count **tables**. Each forecast cell can group several distinct notices. `table_days` shows where the source puts that cell. Use the individual printed dates and stretches in `text`, never assume all works apply to every day or train in that span. A notice may repeat across two weeks. Where a cell has separate paragraphs, use `notices` to pair each paragraph with its own links. `page_notes.replacement_buses` carries the source’s replacement bus resources where present. Report `meta.skipped` and `meta.warnings` for incomplete coverage. Forecast weeks with no readable entries appear in `page_notes.unavailable_periods` and count towards the total only.

The source labels “This week” and generally omits years. Use the printed labels without adding a year. Local service dates use Australia/Melbourne. Update and retrieval timestamps are UTC. Stale tables carry a warning. Unverifiable table layouts exit 6, unknown line names exit 2. A failed lookup leaves service conditions unknown.

© Copyright State of Victoria (Department of Transport and Planning). [Copyright terms](https://transport.vic.gov.au/website-terms/copyright) apply [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exclusions including third-party content, images and branding. Tables and links extracted and reformatted. No endorsement implied.

See [source notes](references/source-notes.md), `scripts/provenance.py`, `scripts/test_contract.py` and `scripts/smoke_test.py`.

Transport Victoria’s robots.txt excludes API and journey planner paths. This lookup reads public web pages outside those paths.

When both cells state “No planned disruptions”, this week’s changes are empty and the warning preserves the message. Keep the forecast. A blank weekly table exits 6.
