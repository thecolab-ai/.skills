---
name: nz-volcano-alert-history
description: "Past volcanic alert levels and aviation colour codes for New Zealand volcanoes: what level Whakaari/White Island, Ruapehu, Tongariro, Taupō or another volcano was at on a date, and when it changed. GeoNet records from 1994 (alert levels) and 2009 (aviation codes). For the level right now, bulletins or eruptions as they happen use geonet-nz. No safety, access or travel advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "GeoNet (Earth Sciences New Zealand)"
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
  thecolab.source_url: "https://github.com/GeoNet/data/tree/main/volcanic-alert-levels"
  thecolab.allowed_domains: "raw.githubusercontent.com,github.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ volcano alert history

Read [GeoNet's record](https://github.com/GeoNet/data/tree/main/volcanic-alert-levels) of volcanic alert levels and
aviation colour codes at 12 New Zealand volcanoes.

```bash
python3 skills/nz-volcano-alert-history/scripts/cli.py on whakaari 2019-12-09
python3 skills/nz-volcano-alert-history/scripts/cli.py on "White Island" 2026-10-21 --series alert --json
python3 skills/nz-volcano-alert-history/scripts/cli.py history Ruapehu --from 2022-01-01 --to 2022-12-31
python3 skills/nz-volcano-alert-history/scripts/cli.py history Taupō --series alert --json
python3 skills/nz-volcano-alert-history/scripts/cli.py volcanoes
```

- `on VOLCANO DATE` gives every period that touches that New Zealand date. A date with a change has two or more rows.
- `history VOLCANO` gives all recorded periods, oldest first, with optional `--from` and `--to`.
- `--series alert` or `--series aviation` keeps one series. Both are read by default.
- Names work with or without macrons and "Mt", in Māori or English. Raoul Island is under Kermadec Islands and Tarawera is
  under Okataina.

## Reporting

- **For what the level is now, use `geonet-nz`.** A period without an end was in force at the last recorded change.
- Give the level with GeoNet's description and the start and end times. Times are New Zealand time with the offset,
  plus UTC.
- The alert level and the aviation code are separate scales and change at different times. The aviation code is about ash
  risk to aircraft: Green, Yellow, Orange, Red.
- Before July 2014 `system_version` is 1 or 2, where the same number has another meaning. Quote the description.
- When `time_may_be_placeholder` is true, give only the date.
- Alert levels start in 1995 (1994 for Ruapehu) and aviation codes in August 2009. An earlier date returns an empty
  list, which means no record.
- If `partial` is true, name what is missing from `unavailable` or `skipped`.
- An alert level describes volcanic activity. It does not say if a place was open or safe to visit.

Credit GeoNet. The data is under [Creative Commons Attribution 3.0 New Zealand](https://www.geonet.org.nz/policy).

Exit codes: 2 bad input, 4 blocked or rate limited, 5 network failure, 6 the source changed.

`scripts/source.py` reads the files and `scripts/provenance.py` builds the output. `scripts/test_contract.py` runs offline
with `scripts/offline.py`. `scripts/smoke_test.py` also checks the live files. See
[source notes](references/source-notes.md).
