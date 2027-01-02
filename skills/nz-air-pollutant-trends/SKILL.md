---
name: nz-air-pollutant-trends
description: "Past nitrogen dioxide, sulphur dioxide, carbon monoxide and ozone levels at New Zealand air monitoring sites, from Stats NZ. Use for 'how many days was Customs Street or Queen Street over the WHO nitrogen dioxide guideline', hours over the national NO2 standard by site and year, and 'is NO2 or traffic pollution improving' with yearly rates of change and confidence ranges. Historical figures to 2023 for a few council sites. Not today's air quality or health advice, and not PM10, PM2.5 or wood smoke (use lawa-nz)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Stats NZ"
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
  thecolab.source_url: "https://www.stats.govt.nz/tools/environmental-indicators/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ air pollutant trends

Read four [Stats NZ air quality indicators](https://www.stats.govt.nz/tools/environmental-indicators/): nitrogen dioxide (NO2), sulphur dioxide (SO2), carbon monoxide (CO) and ground-level ozone. The skill finds the newest edition itself.

```bash
python3 skills/nz-air-pollutant-trends/scripts/cli.py exceedances --site "Customs Street" --year 2023 --json
python3 skills/nz-air-pollutant-trends/scripts/cli.py exceedances --standard who --council "Greater Wellington"
python3 skills/nz-air-pollutant-trends/scripts/cli.py trends --pollutant NO2
python3 skills/nz-air-pollutant-trends/scripts/cli.py trends --pollutant SO2 --airshed "Mount Maunganui"
python3 skills/nz-air-pollutant-trends/scripts/cli.py findings --pollutant CO
```

- `exceedances` covers NO2 only, by site and year. `national` counts **hours** over 200 µg/m³. `who` counts **days** over 25 µg/m³. Omit `--standard` for both
- `trends` gives the direction, the change per year and its 95% confidence range at each site. `--pollutant all` reads four pages and takes about 90 seconds the first time
- `findings` returns the publisher's own sentences. Use it for SO2, CO and ozone limits, which have no table of counts, and for the wider NZTA roadside network

## Read the results correctly

- **Never add or compare hours with days.** The two limits differ in length, level and purpose
- **No row is not zero.** The WHO file lists only sites that went over at least once, and some years are missing. Each gap is named in `no_record`, and `complete` is false
- **Read `explanation`.** Stats NZ puts the 94 hours at Customs Street in 2022 down to a mobile power generator beside the monitor
- `Indeterminate` means no clear direction. It does not mean unchanged
- Trends for NO2, SO2 and ozone are in µg/m³ per year. CO is in mg/m³ per year, a unit 1,000 times larger
- Sites are few, and often beside busy roads or industry. Do not call them a regional average

## Limits

- Data ends in the year in `latest_data` (2023 in the September 2024 edition)
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests. A first run takes 20 to 40 seconds. Answers are kept for up to one day in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`)
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ and credit the regional councils and unitary authorities

See `references/source-notes.md` for files and columns. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
