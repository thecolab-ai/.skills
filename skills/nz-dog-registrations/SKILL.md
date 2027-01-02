---
name: nz-dog-registrations
description: "Look up registered dog counts by New Zealand council, year and breed in National Dog Database snapshots, including microchipping, desexing and classification counts. No individual dog records or registration fees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Ministry for Cities, Environment, Regions and Transport"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.mcert.govt.nz/our-work/local-government/dog-control/dog-control-statistics/"
  thecolab.allowed_domains: "www.mcert.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ dog registrations

Use the Ministry's [dog control statistics](https://www.mcert.govt.nz/our-work/local-government/dog-control/dog-control-statistics/) to read annual National Dog Database snapshots. Each call downloads one workbook (about 12 MB).

```bash
python3 skills/nz-dog-registrations/scripts/cli.py counts --council Auckland
python3 skills/nz-dog-registrations/scripts/cli.py counts --council Wellington --breed Labrador --year 2024 --json
python3 skills/nz-dog-registrations/scripts/cli.py breeds --council "New Zealand" --json
```

- Omit the year for the latest snapshot. Dates are NZ local, 31 May through 2024 and 30 June thereafter. Retrieval times are UTC.
- Omit the council on `counts` for all 67 council areas plus New Zealand. Match names exactly or by a unique fragment, ignoring case, punctuation and macrons. Use `breeds` for published group labels. Named breeds are pure breeds, meaning no secondary breed recorded. Cross breeds appear as one group.
- Counts are dogs. Preserve the source's national totals and all warnings. Never sum overlapping areas, breed groups or measures. Registration records depend on council uploads and the Ministry has not adjusted them for council comparisons. A reported council total of zero may reflect missing coverage.
- This is a snapshot of database records. It cannot establish current local dog populations, individual registration status or how many dogs were newly registered during a year.

Attribute the Ministry for Cities, Environment, Regions and Transport. The workbook notes link to [CC BY 3.0 NZ](https://creativecommons.org/licenses/by/3.0/nz/), a specific licence under the [site copyright terms](https://www.mcert.govt.nz/copyright/). The fixture trims and reformats published aggregate rows.

See [source notes](references/source-notes.md) for coverage and checks. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live check.
