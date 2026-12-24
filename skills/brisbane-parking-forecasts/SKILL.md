---
name: brisbane-parking-forecasts
description: "Check Brisbane, Australia's hourly parking occupancy forecasts by mobile payment zone and local date. Returns Council’s 0–5 scores for paid parking. Excludes real-time vacancies, prices and parking permission."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/parking-occupancy-forecasting/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Brisbane parking occupancy forecasts

Use [Council’s quarterly forecast](https://data.brisbane.qld.gov.au/explore/dataset/parking-occupancy-forecasting/)
with a seven-digit mobile payment zone and a Brisbane local date.
A zone can cover several meters. Run from this skill folder.

```bash
python3 scripts/cli.py --zone 4000852 --date 2027-01-14
python3 scripts/cli.py --zone 4000847 --date 2027-02-25 --json
```

Replace the example dates as coverage changes. Only today and future dates
inside Council's published period are supported. Days 1–12 of every month
are unavailable because the API appears to swap day and month on some dates.
Never transpose dates to fill gaps.

- Report the zone, date and hour starting in Australia/Brisbane (AEST,
  UTC+10 year-round). Each score covers one hour. Unlisted hours are unknown.
- Keep the published scale. **0 means unavailable** outside operating times
  or during clearways. Council says to check signs. 1 is low occupancy
  with a high chance of a space, 5 high occupancy with a low chance.
  Scores are forecasts. They do not measure free bays or establish permission.
- Include the source URL, last update date (`meta.latest_data`), UTC retrieval
  time, returned and total records for the request. Report `partial` results
  with the skipped count and row identifiers.

Credit © Brisbane City Council under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Use the attribution year in `meta.licence` and note filtering and formatting.
See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` live. JSON uses `scripts/provenance.py`.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
