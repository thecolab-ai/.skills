---
name: brisbane-animal-complaints
description: "Look up quarterly animal complaint counts in Brisbane, Queensland, Australia by suburb, nature, type and reporting level. See council categories for dog and cat attacks, impounds, unregistered dogs and off-leash complaints. These are reports, not verified incidents or findings."
license: MIT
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/animal-related-complaints"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane animal complaints

Use Python 3.10+ and network access from the skill folder.

```bash
python3 scripts/cli.py --suburb Albion
python3 scripts/cli.py --suburb Indooroopilly --quarter 2026-Q3 --json
python3 scripts/cli.py --nature "Attack by Dog" --type "On Person" --json
python3 scripts/cli.py --reporting-level "Dog off-leash"
```

Omit `--quarter` for the latest published calendar quarter. Dates are local
Brisbane time (AEST, UTC+10 year round). Omit the suburb for citywide
counts including records with unknown suburbs.
All filters must match. Text filters match whole labels ignoring case,
accents, quotes and dash styles. Use the unfiltered results for the
quarter to see available labels. Categories can change over time.

- Report `meta.quarter`, `filters` and `matched_reports`. If partial, give
  `skipped_count` and `skipped`. Only readable rows contribute to matched
  and unknown-suburb counts. The published quarter total includes skipped rows.
- Each row counts reports for a distinct nature, type and reporting level. For
  example, a complaint with nature “Animal” and type “Attack” is separate
  from one with nature “Attack by Dog” and type “On Person”.
- Nature and type are initial descriptions. Reporting level gives processing
  detail. Null means unknown. Complaint counts do not measure verified
  incidents, unique animals or findings against owners.
- `meta.quarter_reports` and `reports_without_suburb` cover the entire
  quarter across Brisbane. `latest_data` is the latest quarter in the feed.
  Cite the export, processing time and UTC retrieval time.
  See [source notes](references/source-notes.md).

[Animal related complaints](https://data.brisbane.qld.gov.au/explore/dataset/animal-related-complaints/),
© Brisbane City Council 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI groups and filters records and treats literal NULL as unknown.
robots.txt disallows automated access to this path; check that your use is allowed.
