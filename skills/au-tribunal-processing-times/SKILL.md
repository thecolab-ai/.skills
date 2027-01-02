---
name: au-tribunal-processing-times
description: "Look up Australia's Administrative Review Tribunal (ART) processing times for migration and refugee reviews, including student refusals, cancellations and partner visas. Reports the 50th and 95th percentiles for finalised cases. Excludes Home Affairs application times, individual predictions and other tribunals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Administrative Review Tribunal"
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
  thecolab.source_url: "https://www.art.gov.au/about-us/accountability-and-reporting/processing-times"
  thecolab.allowed_domains: "www.art.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Tribunal review times

Use the [ART processing times page](https://www.art.gov.au/about-us/accountability-and-reporting/processing-times)
for historical review durations. An Australian connection may be needed.
Requests from outside Australia timed out or were reset during testing.

```bash
python3 skills/au-tribunal-processing-times/scripts/cli.py times --json
python3 skills/au-tribunal-processing-times/scripts/cli.py times --category student-refusal
python3 skills/au-tribunal-processing-times/scripts/cli.py times --category protection --json
```

Omit the category for all rows. Use `migration` for the overall migration
figure or `protection` for the separate refugee caseload. Migration subgroups
are `bridging`, `family`, `nomination`, `partner`, `permanent-business`,
`skill-linked`, `student-cancellation`, `student-refusal`, `temporary-work`,
`visitor` and `other`. Printed category labels also work, as do
`refugee` and `"Sponsor approval"`. Matching ignores case, accents, quotes
and dash variations. Never sum these percentiles.

Always cite the returned six-month window and any warnings. Include
`meta.skipped_count` and `meta.skipped` for incomplete results. A request
for an unreadable category fails. Copies of the
page can show different reporting periods. Figures measure elapsed time from
lodgement for reviews **finalised** during those Australian calendar dates.
They exclude character, citizenship and findings of no jurisdiction.
`p50` and `p95` give the durations within which 50% and 95% finished, in
the published units. They cannot establish an individual's wait or deadline.

Python 3.10+ and public network access suffice. JSON returns `meta` and
`results` via `scripts/provenance.py`. Retrieval time is UTC. One page covers
all categories. Exit 2 indicates bad input, 4 blocked access, 5 a network
failure and 6 changed or unreadable data. See [source checks](references/source-notes.md).

[ART copyright](https://www.art.gov.au/copyright) reserves rights except
as permitted by the Copyright Act 1968. The notice permits unaltered copies
retaining that notice for personal non-commercial or internal organisational
use. Seek authorisation for other uses. This tool extracts factual durations
and dates. No licence to redistribute Tribunal material is supplied.

The tribunal’s robots.txt excludes search and administrative paths and permits these public report pages.
