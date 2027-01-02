---
name: act-parking-fines
description: "Look up historical Canberra parking infringements in the ACT, Australia by month, location, offence and notice type with recorded penalty totals in AUD. No individual notices, current fine rates or payment data."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "transport"
  thecolab.source_owner: "Access Canberra, ACT Government"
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
  thecolab.source_url: "https://www.data.act.gov.au/Transport/Parking-Offences-and-Fines/dnuu-bn2s"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT parking offences and fines

Look up one past calendar month from this skill folder.

```bash
python3 scripts/cli.py 2026-11 --location Garran
python3 scripts/cli.py 2026-11 --location Kingston --json
python3 scripts/cli.py 2026-11 --offence "Loading Zone" --json
python3 scripts/cli.py 2026-11 --type PIN_MAO --location City --json
```

- Month is by date of offence in Canberra (AEST or AEDT). Use a month
  from July 2021 before the latest month in the dataset. Reporting can
  change. `latest_data` is the latest offence date across the dataset.
  Retrieval time is UTC.
- Location matches an exact source label. Offence matches part of its
  published description. Both ignore case. Filters combine. Without a
  location, results include blank locations. The unlocated count in the
  metadata covers the whole ACT month before filtering.
- Report matching infringements and recorded penalties in AUD by offence.
  Totals include all notice types by default. Use `--type` for one source
  category, `PIN` (Parking Infringement Notice), `PIN_LPR` (Licence Plate
  Recognition) or `PIN_MAO` (Mail Out).
  Each daily row can represent several infringements. Missing penalty
  amounts make the affected offence total and the overall matching amount
  unknown. Preserve explicit zeros. Missing groups are unknown.
- If `partial` is true, report the skipped daily groups and describe all
  totals as covering verified rows only. The month’s unlocated count is
  then unknown. A search miss with skipped groups exits 6.
- These historical totals cannot establish amounts paid, collections,
  current fines or the status of an individual notice.

Credit [Access Canberra, ACT Government](https://www.data.act.gov.au/Transport/Parking-Offences-and-Fines/dnuu-bn2s)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Daily aggregates are filtered and summed. See [source notes](references/source-notes.md).

The ACT data portal’s robots.txt asks for one second between requests.
