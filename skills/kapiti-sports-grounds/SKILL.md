---
name: kapiti-sports-grounds
description: "Read Kāpiti Coast District Council's dated New Zealand sports ground board for field labels by park, suburb and sport, including closures and seasonal reporting limits. No live access, match decisions or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "kapiti-coast"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Kāpiti Coast District Council"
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
  thecolab.source_url: "https://www.kapiticoast.govt.nz/explore-kapiti/recreation/parks-and-reserves/sportsgrounds/sports-ground-status/"
  thecolab.allowed_domains: "www.kapiticoast.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Kāpiti Coast sports ground board

Use the [Kāpiti Coast District Council field board](https://www.kapiticoast.govt.nz/explore-kapiti/recreation/parks-and-reserves/sportsgrounds/sports-ground-status/).
Run from the repository root.
Cloud requests were intermittently blocked. If refused, run from a home connection.

```bash
python3 skills/kapiti-sports-grounds/scripts/cli.py --place Paekakariki
python3 skills/kapiti-sports-grounds/scripts/cli.py --place Otaki --field cricket --json
python3 skills/kapiti-sports-grounds/scripts/cli.py --place Mazengarb --label open --field "Touch Field 2"
```

Omit filters for the full board. Match part of a park or suburb with
`--place` and part of the council field name with `--field`, ignoring case
and macrons. `--label` accepts open or closed as printed on the board.

**Give the board timestamp before reporting each label.** Preserve warnings
and identify the park, suburb and field. The headings and text in
`meta.page_notices` cover the whole page and can refer to another park.
Treat estimated reopening dates as estimates. If `partial` is true, give
`skipped_count` and the names in `skipped`. These cover the full board.
The board can be stale. Current access, ground bookings and individual
fixtures are unknown even when a label says Open.

The council describes winter updates by 2.30pm on business days from April
to September, no summer closure notifications and separate arrangements
for weekends. The status timestamp uses Pacific/Auckland time. The page
edit date can differ. `--json` returns the board timestamp in `meta.latest_data`,
UTC retrieval time, source URL and listed and returned field counts.
An earlier NZ day triggers a stale warning.

Invalid or unmatched filters exit 2, access and network failures 4 or 5,
unverifiable matches, changed layouts or future-dated boards 6. Treat errors as unknown.

© Kāpiti Coast District Council. Its [conditions of use](https://www.kapiticoast.govt.nz/legal-notices/copyright-and-conditions-of-use/)
limit use to that permitted under the Copyright Act 1994. Identify and
link to the council. Substantial republication needs prior written
permission. See [source notes](references/source-notes.md).
