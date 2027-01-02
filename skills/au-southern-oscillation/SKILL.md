---
name: au-southern-oscillation
description: "Australian Southern Oscillation Index (SOI) from Queensland Long Paddock. Check recent daily contributors, 30 and 90 day averages, Darwin and Tahiti pressures, or monthly SOI by year from June 1991. Uses the 1887–1989 baseline by default and offers monthly 1933–1992 comparisons from 1999. No ENSO declaration, phase prediction or rainfall forecast."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Queensland Government, Long Paddock"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.longpaddock.qld.gov.au/SeasonalClimateOutlook/SouthernOscillationIndex/30DaySOIValues/Last30daysSOIindexValues.ribs"
  thecolab.allowed_domains: "data.longpaddock.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Southern Oscillation Index

Run from the skill directory. Read either the last 30 published dates or
the available calendar months of a year from June 1991 onwards.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --year 2026 --json
python3 scripts/cli.py --year 2026 --base 1933-1992 --json
```

- Quote **Queensland Long Paddock**, the selected baseline (`meta.baseline`),
  date, period, source URL and UTC retrieval time. The index has no units.
  Default to 1887–1989. Use `--base 1933-1992` with `--year` for the
  comparison series starting January 1999. Keep the two series separate.
- Recent readings are preliminary, oldest first. Use the final row and
  its own date for the latest usable daily
  contributor and published 30 and 90 day averages. Darwin and Tahiti
  barometric pressures are in hPa. Observation times are unspecified.
- Monthly results list unavailable months at the ends of the series. In
  metadata, latest_data and source_total refer to the whole selected file.
  Report skipped dates from `meta.skipped` separately from unpublished
  months. The file's final date may have an unusable reading.
  A partial current year is common. Avoid treating the current month as final.
- Daily and monthly files update independently. The summary on the dashboard
  may lag its dated table. No ENSO classification or rainfall outlook is given.

## Terms

© The State of Queensland 2026. Preserve attribution and copyright, link
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and indicate
changes such as reformatting. The [Queensland copyright terms](https://www.qld.gov.au/legal/copyright)
exclude third-party rights, logos, trade marks and separately licensed
material. See [source notes](references/source-notes.md).

A header without historical readings is an incomplete monthly file and exits 6.
