---
name: sa-river-murray-ferries
description: "Check South Australian River Murray ferry notices by crossing. Returns dated operational wording, temporary closures or restrictions and published alternative crossings. No live confirmation, route planning or travel advice."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Adelaide time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.category: "transport"
  thecolab.source_owner: "Government of South Australia"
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
  thecolab.source_url: "https://www.sa.gov.au/topics/boating-and-marine/river-murray-ferries/ferry-locations-and-operational-status"
  thecolab.allowed_domains: "www.sa.gov.au,creativecommons.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# River Murray ferry notices

Use `scripts/cli.py` for the [Government of South Australia ferry tables](https://www.sa.gov.au/topics/boating-and-marine/river-murray-ferries/ferry-locations-and-operational-status). Report the **status table update time with every answer**. The notice can be weeks old. Current service, road access and availability of alternative crossings are unknown.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --crossing Mannum
python3 scripts/cli.py --crossing Lyrup --json
```

Search a crossing name by case-insensitive substring. Keep both Mannum entries separate. Omitting the filter returns both sections above and below Lock 1. A missing match gives an error.

- Quote `published_status` as wording from the dated table. Include `restrictions` alongside it, even when the status reads “Currently operational”. Preserve any date range and avoid presenting expired notices as current. A blank cell returns null and gives no assurance of unrestricted access.
- `alternative_crossings` preserves the state's wording and spelling. Do not select a route or infer that a named alternative is running.
- `meta.latest_data` is the status block's last update. Local time is assumed to be Australia/Adelaide (ACST UTC+09:30 or ACDT UTC+10:30 in daylight saving). `meta.retrieved_at` is UTC. The separate page footer date is unrelated.

Include `meta.attribution` with the [CC BY 4.0 licence](https://creativecommons.org/licenses/by/4.0/) and identify edits such as extraction and filtering. [SA.GOV.AU copyright](https://www.sa.gov.au/copyright) excludes images, emblems and trademarked material, and specific terms take precedence. No endorsement is implied. See [source notes](references/source-notes.md).
