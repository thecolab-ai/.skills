---
name: wa-demersal-species
description: "Search Western Australia's West Coast demersal scalefish closure list for a species or family, including additional examples, exclusions and published closure wording. No identification, fishing permission, live status or complete list."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "WA Department of Primary Industries and Regional Development"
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
  thecolab.source_url: "https://www.dpird.wa.gov.au/environment-and-sustainability/sustainable-fisheries/demersal-scalefish-resources/demersal-closure-species/"
  thecolab.allowed_domains: "www.dpird.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA West Coast demersal closure species list

Run from the skill folder. No query gives all published rows. Search for
a case-insensitive substring in key species, groups, qualifications or
additional examples. Each result includes the whole row. A label may
mention a species as an exclusion or list it separately.

~~~bash
python3 scripts/cli.py "chinaman rockcod"
python3 scripts/cli.py dhufish --json
~~~

Give the [DPIRD source](https://www.dpird.wa.gov.au/environment-and-sustainability/sustainable-fisheries/demersal-scalefish-resources/demersal-closure-species/),
page modification timestamp, UTC retrieval time, returned and total rows.
Include the exact matching label in context, the family footnote, geographic
and boat-based scope, and seasonal wording. Preserve exclusions and
cross-references. The page timestamp may predate the text. Freshness
and exact reopening date are unknown. WA uses AWST (UTC+08:00).

This single page lists examples. A match does not establish that a species
is covered, and absence never implies permission. Do not identify fish,
determine fishing rights, infer an opening day or confirm current status.
Report partial results and skipped rows. Invalid input or no match exits
2, blocked access 4, network failure 5, and changed, expired or inconclusive
information 6.

© Department of Primary Industries and Regional Development. Its
[terms](https://www.dpird.wa.gov.au/terms-of-use/) limit use to accessing
department information and linking to its activities, products or services.
Commercial reproduction or reuse requires prior written permission, subject
to the stated exceptions. See [source notes](references/source-notes.md).
