---
name: au-abn-lookup
description: "Look up an Australian Business Number (ABN) to fetch the entity name, type, ABN status, GST registration text, main business location, registered business names and source dates from ABN Lookup. Single ABN only. Excludes name searches, historical entries and tax advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Government ABN Lookup"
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
  thecolab.source_url: "https://abr.business.gov.au/"
  thecolab.allowed_domains: "abr.business.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Business Number lookup

Use `scripts/cli.py` for one public ABN record. Quote a number with spaces.
No API key or login is required.

```bash
python3 skills/au-abn-lookup/scripts/cli.py '88 000 014 675'
python3 skills/au-abn-lookup/scripts/cli.py 50169561394 --json
python3 skills/au-abn-lookup/scripts/cli.py 50169561394 --business-names --json
python3 skills/au-abn-lookup/scripts/cli.py 88000005765 --json
```

- Cite the source URL and extraction date. Keep the ABN and GST statements
  separate and include their effective dates where shown. Never infer GST
  registration from an active ABN or interpret tax liability.
- `--json` returns one result with the entity name, type, ABN status, GST text,
  main business location and source dates. The location is as published and
  may be only a state and postcode. No name search, history, tax concessions
  or deductible gift recipient information.
- Add `--business-names` to check a receipt against the registered names and
  their published start dates. `business_names` is null when that table is
  absent. Retain warnings about skipped rows. Legacy trading names are excluded.
- `meta.latest_data` is the record extraction date. `abn_last_updated` dates
  the last change. Both are calendar dates without a stated zone.
  `retrieved_at` is UTC. Report errors as unknown. Do not reconstruct
  withheld fields or assume an invalid number indicates cancellation.
- Invalid numbers exit 2. Confirmed no-record notices exit 0. A missing record
  leaves registration unknown. Incomplete or mismatched notices exit 6.

## Access and terms

The [ABN Lookup disclaimer](https://abr.business.gov.au/Home/Disclaimer)
describes free access to a partial register and gives no guarantee of accuracy,
currency or completeness. No data reuse licence was identified.
[robots.txt](https://abr.business.gov.au/robots.txt) blocks specific crawlers. Check that your use is allowed.
It lists specific AI agents and signals reference use and no AI training.
Use only for an individual lookup. See [source notes](references/source-notes.md)
for parsing and failure conditions.
