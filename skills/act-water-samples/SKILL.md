---
name: act-water-samples
description: "Look up dated ACT recreational water test results in Canberra, Australia. Returns 2026–27 lake and river enterococci fields, including NS markers, by site and date. Excludes Lake Burley Griffin, algae, closures and swimming safety."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "ACT Government"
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
  thecolab.source_url: "https://www.data.act.gov.au/d/h2te-g7yz"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT lake and river samples

Read the ACT Government's [2026–27 recreational lakes and rivers enterococci table](https://www.data.act.gov.au/d/h2te-g7yz). Lake Burley Griffin has a [separate reporting authority](https://www.act.gov.au/environment/water/water-quality/how-water-quality-is-monitored).

```bash
python3 skills/act-water-samples/scripts/cli.py --site Cotter
python3 skills/act-water-samples/scripts/cli.py --site MR/10 --date 2026-12-21 --json
python3 skills/act-water-samples/scripts/cli.py --date 2026-10-19 --json
python3 skills/act-water-samples/scripts/cli.py --site "Uriarra East and West" --history --json
python3 skills/act-water-samples/scripts/cli.py --bbox 149,-35.5,149.2,-35.1 --format geojson
```

- Omit `--site` for all 17 sites, or supply an exact code or case-insensitive name fragment. Dates use Canberra local time (Australia/Sydney). Omit `--date` for the latest date with published Micro fields, which may include `NS`. The CLI warns if the latest report is over ten days old. Explicit dates always request historical records.
- Use `--history` instead of `--date` to see populated dates newest first. Each row has its own date and `report_date` is null. Names match “and” or “&”, ignoring accents, quotes and dash styles.
- Site coordinates come from Location 1. Use `--bbox minLon,minLat,maxLon,maxLat` for local point containment including boundaries in WGS84. Use `--format geojson` for a FeatureCollection with longitude first. Spatial requests skip unlocated records.
- If `partial` is true, report any skipped rows, incomplete dates and `coordinate_issues` across the season. Invalid coordinates leave the dated Micro fields available for ordinary lookups. Only spatial requests exclude those records.
- Report the site, date, Micro Result and Micro Compliance together. Keep qualifiers like `<2`. The table specifies neither measurement units nor the meaning of `NS`. An `NS` entry can carry Yes or No. Never treat it as a numeric reading, carry forward an older result or infer a threshold.
- These fields cannot establish algal conditions, final compliance, current water quality, closures or safety. [ACT City Services](https://www.cityservices.act.gov.au/news/water_quality_in_our_lakes_and_ponds) separately publishes recreational status.
- Include source URL, portal update, retrieval time (both UTC), matched sites and report date. JSON metadata also gives the latest populated date, table and populated row counts, date count and paging completeness. Empty scheduled rows are excluded.
- Errors exit 2 for unknown site, unpublished date or invalid input, 3 for missing zone data, 4 for access limits, 5 for network failure or 6 for unverifiable data. See [source notes](references/source-notes.md).

Credit ACT Government for these filtered and reformatted data. [ACT copyright](https://www.act.gov.au/copyright) generally permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), subject to exceptions including third-party content. No separate dataset licence is stated.

The ACT data portal’s robots.txt asks for one second between requests.
