---
name: nz-groundwater-indicators
description: "National groundwater quality figures for New Zealand from Stats NZ: how many monitored bores and springs exceeded drinking water limits for nitrate, E. coli, arsenic, manganese and other measures, and how many sites are getting better or worse over 20 years. Use for 'how many groundwater sites exceed the nitrate limit', 'is groundwater nitrate rising', aesthetic limits, reference ranges and yearly rates of change. National counts only: not a named bore or region (use lawa-nz), not whether tap or bore water is safe to drink, not rivers or lakes."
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

# NZ groundwater indicators

Read the national [Stats NZ groundwater quality indicator](https://www.stats.govt.nz/indicators/groundwater-quality-data-to-2024/). The skill finds the newest edition itself.

```bash
python3 skills/nz-groundwater-indicators/scripts/cli.py thresholds --measure nitrate --json
python3 skills/nz-groundwater-indicators/scripts/cli.py thresholds --kind aesthetic
python3 skills/nz-groundwater-indicators/scripts/cli.py trends --measure nitrate
python3 skills/nz-groundwater-indicators/scripts/cli.py trends --direction increasing
python3 skills/nz-groundwater-indicators/scripts/cli.py reference-ranges --measure nitrate
python3 skills/nz-groundwater-indicators/scripts/cli.py rates --measure nitrate
```

| Command | Answers | Period in the 2024 edition |
|---|---|---|
| `thresholds` | Sites over a limit at least once. `--kind mav` (default) is the drinking water maximum acceptable value, `--kind aesthetic` is taste, look and smell | April 2019 to March 2024 |
| `reference-ranges` | Sites whose median is outside the natural range | April 2019 to March 2024 |
| `trends` | Sites by trend direction, for 24 measures | April 2004 to March 2024 |
| `rates` | Spread of yearly percent change across sites, for 7 measures | April 2004 to March 2024 |

Omit `--measure` to list every measure.

## Read the results correctly

- **Say "of the sites assessed", and give the count.** Each measure has its own number of sites. In the 2024 edition 1,173 sites count for nitrate limits and 512 for nitrate trends
- **Not a drinking water result.** Stats NZ says the comparison gives context and does not necessarily represent drinking water sources. Never use it to tell someone their water is safe or unsafe
- A site counts if one sample went over the limit at any time in the five years. Nitrate is nitrate-nitrogen
- For most measures more is worse, but not all. Report the direction as published
- E. coli has a limit result but no trend: Stats NZ judged the sampling too infrequent. `trends --measure "E. coli"` therefore returns an error, not a zero
- `limit` is the value printed on the page, with `limit_unit` beside it
- In `reference-ranges`, nitrate comes from the page's text, which gives one percentage and no split above and below
- `rates` leave out outliers, as Stats NZ does, so `min` and `max` are the ends of its box plot

## Limits

- Updated every few years. Check `latest_data` and `release.published` before calling it current
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests. A first run takes 10 to 30 seconds. Answers are kept for up to one day in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`)
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ, and credit the regional councils, unitary authorities, GNS Science and ESR for the measurements

See `references/source-notes.md` for how the page is read. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
