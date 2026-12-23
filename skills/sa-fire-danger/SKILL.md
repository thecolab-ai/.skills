---
name: sa-fire-danger
description: "Check South Australian fire danger forecasts, total fire ban flags and Fire Behaviour Index by CFS district and date, including Adelaide Metropolitan and Mount Lofty Ranges. Excludes active incidents, permit rules and property lookups."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Adelaide zoneinfo and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "SA Country Fire Service"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://data.eso.sa.gov.au/prod/cfs/criimson/fireDangerRating.xml"
  thecolab.allowed_domains: "data.eso.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian fire danger and total fire bans

Run from the skill folder. No filter lists the 15 CFS fire ban districts
for today in Australia/Adelaide (ACST or ACDT).

```bash
python3 scripts/cli.py
python3 scripts/cli.py --district "North East Pastoral" --json
```

Use the exact district label ignoring case. To select a different day,
pass `--date YYYY-MM-DD` using one of `meta.forecast_dates`. Unknown
districts and dates outside the published range give an error.

Return the date, district, rating, total fire ban flag, unitless Fire
Behaviour Index (FBI), update time and warning together. Keep "No Rating"
as published. CFS can set ratings independently of the index. Future bans
can change. A false flag cannot establish permission to burn. See the
[CFS district map and notes](https://www.cfs.sa.gov.au/warnings-restrictions/restrictions/total-fire-bans-ratings/).

## Source and reuse

CFS [lists the feed](https://www.cfs.sa.gov.au/warnings-restrictions/warnings/rss-feeds/).
On data.eso.sa.gov.au, robots.txt disallows automated access to this path; check that your use is allowed.
The [CFS copyright statement](https://www.cfs.sa.gov.au/home/copyright/)
gives [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) for covered
content. Exceptions include emblems, images and trademarks. Specific terms
prevail and third-party material may require permission. Retain the supplied
attribution, describe filtering and reformatting and imply no endorsement.

The fixture is a trimmed extract from The Government of South Australia,
SA Country Fire Service Fire Danger and Total Fire Ban Information, sourced
on 2026-12-23, [CFS XML](https://data.eso.sa.gov.au/prod/cfs/criimson/fireDangerRating.xml).

See `references/source-notes.md` for completeness and timestamp checks.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
