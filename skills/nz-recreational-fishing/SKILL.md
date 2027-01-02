---
name: nz-recreational-fishing
description: "Look up New Zealand recreational finfish rules by MPI sea fishing area and species, including combined bag limits, daily limits, minimum lengths, mesh sizes and table notes. Excludes local closure checks, shellfish, crayfish, commercial quotas and decisions about whether fishing is allowed."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Ministry for Primary Industries"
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
  thecolab.source_url: "https://www.mpi.govt.nz/fishing-aquaculture/recreational-fishing/fishing-rules"
  thecolab.allowed_domains: "www.mpi.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ recreational finfish rules

Use the area named on [MPI's fishing rules map](https://www.mpi.govt.nz/fishing-aquaculture/recreational-fishing/fishing-rules). Confirm the area with the user if unclear. Kaikōura has a separate page within the South-East region. Area choices are `auckland-kermadec`, `central`, `challenger`, `chatham-rise`, `fiordland`, `kaikoura`, `south-east` and `southland`.

```bash
python3 scripts/cli.py auckland-kermadec --species snapper --json
python3 scripts/cli.py kaikoura --species "blue cod"
python3 scripts/cli.py fiordland --species kingfish --json
```

Omit `--species` to see every finfish table row, including baitfish and eels. The filter matches all supplied words in the row label, ignoring case and macrons. Species groups and aliases can differ from local names. If no row matches, check the full table and the linked source. Never infer that a species is unrestricted.

**These are partial rules.** Check the linked MPI page for local closures, other restrictions, updates and maps before reporting a limit. Pass on uncertainty and give the page link and review date. Never decide whether fishing is permitted or turn these rows into a personal allowance.

- Keep every applicable area qualifier, footnote, combined limit and species limit together. Read `meta.area_introduction`, `context`, `table_notes` and `additional_rules` with the rows. `related_page_headings` flags some other sections for checking. It does not contain all closures.
- Cell headings retain MPI's units (centimetres for fish length and millimetres for mesh). Newlines can distinguish fisher and vessel figures. Keep the matching labels with them. `shared_limit_rows` lists species covered by one merged limit cell. Do not assign each species a separate allowance.
- Preserve dashes, blank cells (null), no-take wording and references to other tables. `latest_data` is MPI's page review date in New Zealand, distinct from effective dates. Retrieval timestamps are UTC.

[Copyright terms](https://www.mpi.govt.nz/about-this-site/mpi-copyright) license MPI Crown material under CC BY 4.0 unless stated otherwise. Attribute MPI and identify changes. Third-party material is excluded.

See [source notes](references/source-notes.md) for parsing and freshness limits. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live check.
