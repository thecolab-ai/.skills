---
name: brisbane-dog-registrations
description: "Look up dog registration counts by breed and suburb in Brisbane, Australia, from the council animal permits snapshot. Excludes other permits and individual dogs or owners."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "government"
  thecolab.source_owner: "Brisbane City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/current-animal-related-permits/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane dog registrations

Count records marked **Dog Registration** and **Current** in Brisbane City
Council's [Animal permits snapshot](https://data.brisbane.qld.gov.au/explore/dataset/current-animal-related-permits/).
A Dog Permit is a separate category. These counts cannot establish how many
dogs live in a suburb today.

Run from the skill folder. With no filters the default breakdown is by breed.

```bash
python3 scripts/cli.py --suburb "The Gap"
python3 scripts/cli.py --by suburb --breed "Labrador Retriever" --json
python3 scripts/cli.py --breed "Border Collie" --suburb "The Gap" --json
```

- Use exact council breed and suburb names, ignoring case. Combine both to
  check one pair. Filters run locally on aggregate counts.
- Report matched registrations out of verified citywide registrations,
  the grouping, source, retrieval time and `latest_data`. This is the data
  processing timestamp in Brisbane time (AEST, UTC+10). The observation date
  is unknown. Flag snapshots older than 90 days as stale.
- Give the `partial` warning when present. Null labels appear as unknown
  groups and cannot match a filter on that field. Report `unknown_labels`
  citywide, any skipped group positions and count, and `paging_complete`.
  Unmatched names or combinations give exit 2. Do not infer zero dogs.
  Blocked access exits 4, network failure 5 and unreliable export 6.

© Brisbane City Council. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit Council, link the dataset and licence, and identify filtering and
grouping. [Terms](https://data.brisbane.qld.gov.au/terms/terms-and-conditions/)
apply. [robots.txt](https://data.brisbane.qld.gov.au/robots.txt) disallows
automated access to this API path. Check that your use is allowed.
See [source notes](references/source-notes.md).
