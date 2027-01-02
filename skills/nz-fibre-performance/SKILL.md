---
name: nz-fibre-performance
description: "How reliable the wholesale fibre network is in each NZ area, month by month since October 2022, for Chorus, Enable, Northpower Fibre and Tuatahi First Fibre: average minutes of unplanned downtime, number of faults, share fixed within the expected time or still broken after 2 days, how long new connections take, and how many premises the network passes. Commerce Commission disclosures. Use for 'how often does fibre go down in Whangārei', 'how fast does Chorus fix faults in Dunedin', 'how many premises does Enable reach'. Published months later: not for an outage now, an address check, your retail provider's service or internet speed. For fibre prices use nz-fibre-wholesale-prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Commerce Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/fibre/regulated-fibre-provider-performance-and-data/information-disclosed-by-fibre-providers/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ fibre performance by area

What the four regulated fibre networks told the Commerce Commission about downtime,
faults, connection times and reach, by area. No key. Standard library only.

```bash
python3 skills/nz-fibre-performance/scripts/cli.py downtime --area Whangārei --layer 1
python3 skills/nz-fibre-performance/scripts/cli.py faults --area Dunedin --months 3 --json
python3 skills/nz-fibre-performance/scripts/cli.py connections --area Hamilton --provider Tuatahi --from 2024-04 --to 2024-06
python3 skills/nz-fibre-performance/scripts/cli.py premises --provider Enable --all-years
python3 skills/nz-fibre-performance/scripts/cli.py premises --area Whangarei --forecast --json
python3 skills/nz-fibre-performance/scripts/cli.py areas
```

Monthly commands give each provider's newest 12 months unless `--months`, or `--from` and
`--to`, say otherwise.

## Reading the answer

- **These are wholesale networks**: Chorus, Enable (Christchurch), Northpower (Whangārei) and
  Tuatahi (Hamilton, Tauranga, New Plymouth, Whanganui and nearby). Some towns have two, and both are returned.
- **The networks stop at different months.** In release 2026.07.1 Chorus runs to December 2025, Enable to
  June 2025, Northpower and Tuatahi to March 2025. Give the month with each figure; `meta.newest_month_by_provider` has them.
- `average_unplanned_minutes_per_connection` is the figure for "how often does it go down": minutes that
  month averaged over every connection. `unplanned_minutes_all_connections` adds everybody's minutes together and
  looks huge.
- Layer 1 is the fibre line. Layer 2 is the service on it. They overlap, so do not add them.
- "How quickly are faults fixed" is answered by `restored_within_expected_time_percent` and
  `not_restored_within_2_days_percent`. Hours to repair are not published.
- `premises_passed` counts premises that could connect, not customers. `All areas` is the provider's
  own total. Forecasts appear only with `--forecast` and are labelled in `kind`.
- A null means the source gave no figure. For `median_days` it can also mean nothing was connected that month.
- `meta.complete` is false when months asked for are missing, records could not be read or
  `--limit` cut the list. `meta.warnings` says which.

## Limits

- Areas are the providers' own, such as "Auckland, Pukekohe, Waiheke Island and Waiuku". They say nothing about
  one street or address. An area the source does not list is refused with the list to choose from.
- Not for an outage happening now. Not for speeds: use `nz-measured-broadband`. For wholesale prices use
  `nz-fibre-wholesale-prices`.
- Traffic, port use and customer survey figures are in the same files but not returned.
- [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/) excludes identified third-party material. Credit the Commerce Commission and the fibre provider.

Exit codes: 2 unknown area, provider or month, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
