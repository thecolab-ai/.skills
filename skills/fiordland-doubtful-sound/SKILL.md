---
name: fiordland-doubtful-sound
description: "Check RealNZ Doubtful Sound day and overnight cruises from Manapouri, New Zealand. Read adult starting prices, lunch charges, trip duration, coach options, check-in, parking, accessibility and overnight cabin rules. No live availability or quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "RealNZ"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.realnz.com/en/experiences/day-cruises/doubtful-sound-wilderness-cruises/"
  thecolab.allowed_domains: "www.realnz.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Doubtful Sound cruises from Manapouri

Run inside this directory to read the RealNZ [Wilderness day cruise](https://www.realnz.com/en/experiences/day-cruises/doubtful-sound-wilderness-cruises/) or [overnight cruise](https://www.realnz.com/en/experiences/overnight-cruises/doubtful-sound-overnight-cruises/).

```bash
python3 scripts/cli.py day
python3 scripts/cli.py overnight --json
```

- Quote the NZD starting price per adult, included transfers, separate picnic price per person and optional coach connections. No dated quotes, promotions, vacancies, transactions or individual cabin prices.
- Distinguish day cruise time on the sound from the whole trip. Keep the check-in lead time. A day departure time is unknown. The day FAQ printed “8pn” while the extras list showed “8pm” for the lunch cutoff when checked. Report the discrepancy.
- Use `getting_there`, `parking`, `mobility` and `accessibility` for transfers and boarding requirements. Overnight also includes `luggage`, `picnic_timing` and `second_day_lunch`. The two-night inclusions and picnic FAQ differ on day-two lunch. Quote the distinction and keep the warning. Missing details are unknown.
- Keep the one-night departure and return separate from winter two-night sailings. Include the vessel-specific coach limits in `coach_by_vessel`. Report private cabin, twin compartment and family share conditions and the cabin FAQ together with child, infant and online booking restrictions. Include supervision and age conditions for water activities. No age-based fare calculations.
- Both commands accept `--json`. Keep `meta.warning`, source URL, page edit (`latest_data` from the [sitemap](https://www.realnz.com/sitemap.xml)) and UTC retrieval time with the single cruise record. Times are Pacific/Auckland. The edit date cannot confirm fare validity.
- Two unpaged public reads. Invalid arguments exit 2, access refusals 4, network failures 5 and inconsistent prices or missing required fields 6. Report warnings for page edits over a year old.

© RealNZ. [Terms and conditions](https://www.realnz.com/en/terms-conditions/) cover trips and cancellations. The ban on automated entries concerns promotions. No open licence found. Check permission for commercial use and republication.

See [source notes](references/source-notes.md). JSON uses `scripts/provenance.py`. Check with `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

RealNZ robots.txt permits search and AI input and excludes AI training.
