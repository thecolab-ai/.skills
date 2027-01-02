---
name: nsw-solar-benchmarks
description: "Look up NSW all-day solar feed-in tariff benchmark ranges in Australia by financial year from IPART. Includes historical ranges from 2018-19 and flags unit conflicts. Excludes retailer offers and time-of-day prices."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Independent Pricing and Regulatory Tribunal (IPART)"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.ipart.nsw.gov.au/Home/Industries/Energy/Retail-prices/Solar-Energy"
  thecolab.allowed_domains: "www.ipart.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW all-day solar feed-in benchmarks

Look up IPART's published all-day benchmark for the value of solar electricity exported to the grid in New South Wales. Retailers may offer a different rate or no feed-in tariff. This lookup excludes time-of-day rates and individual plans.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --year 2026-27 --json
python3 scripts/cli.py --year 2020-21 --json
```

Omit `--year` for all available financial years from 2018–19. Use a start year, hyphen and two-digit end year. The CLI returns JSON. Give the period, lower and upper values in Australian cents per kWh, and any `unit_warning` together.

**Check the unit.** The 2026–27 table prints c/kW. IPART's summary and all-day fact sheet state c/kWh for the same values. The CLI preserves the printed range and uses the summary unit only when the year and both numbers agree. A discrepancy marks the selection partial. An unresolved unit or conflicting range is skipped.

`period` uses July to June in Australia/Sydney. `latest_data` is the latest verifiable year in the source, including for historical queries. `retrieved_at` is UTC. Check `partial`, `missing_years`, `skipped`, `summary_year` and `stale` before reporting. Cite IPART and the source. See [source notes](references/source-notes.md).

© Independent Pricing and Regulatory Tribunal (2026). For current information go to [IPART](https://www.ipart.nsw.gov.au/Home). Adapted from the Solar feed-in tariffs overview under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/). [IPART's copyright terms](https://www.ipart.nsw.gov.au/Home/About-IPART/Footer-Links/Copyright) exclude third-party material, branding and other specified works. Use high-level links, open separately and avoid implying endorsement.

The site’s robots.txt excludes /search/ and permits the public pages read here.
