---
name: brisbane-parking-meters
description: "Read Brisbane, Australia parking meter rates, maximum stays, paid hours, restrictions and mobile zone numbers by street, suburb, meter or map area. No vacancies, fee calculations or permission to park."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "transport"
  thecolab.source_owner: "Brisbane City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/brisbane-parking-meters/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane parking meter zones

Use Python 3.10+ from the skill folder.

```bash
python3 scripts/cli.py --street "Adelaide St" --suburb "Brisbane City"
python3 scripts/cli.py --meter 4178 --json
python3 scripts/cli.py --zone 4000891 --bbox 153.028,-27.465,153.029,-27.464 --format geojson
```

- Combine exact street and suburb labels (case insensitive), meter number,
  seven-digit mobile payment zone and map area. Use council abbreviations
  such as ST and RD. A mobile zone can cover several meters.
- Report the meter number, street section, category, operating days and
  times, restrictions, tariff zone, maximum stay and cap together. Brisbane
  uses AEST (UTC+10 all year). Quote compound labels like `4P-12P` as given.
- Hourly rates are in AUD. The council defines `tar_rate_weekday` as
  weekdays 07:00–19:00, `tar_rate_ah_we` as weekdays 19:00–22:00 and
  weekends 07:00–19:00, and `mc_rate` as the motorcycle rate.
  `max_cap_chg` gives the published cap in AUD. A null means unknown.
  Keep explicit free-period wording in `tar_zone`. Flag conflicts between
  rate fields and operating hours. Do not infer charges, permission to
  park, current restrictions or availability.
- `--bbox minLon,minLat,maxLon,maxLat` applies local inclusive containment
  to WGS84 meter points in degrees. The point does not define the whole
  zone. GeoJSON returns a FeatureCollection. JSON returns meta and results.
- Report total matches, any truncation, UTC processing and retrieval times.
  The processing date is for the directory. Individual tariff effective
  dates are unknown. Limit defaults to 20 (1–1000), ordered by meter number.

Credit [Brisbane City Council](https://data.brisbane.qld.gov.au/explore/dataset/brisbane-parking-meters/)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Results
are filtered and rates converted to numbers. The portal's
[robots.txt](https://data.brisbane.qld.gov.au/robots.txt) disallows
automated access to this API path. Check that your use is allowed.
See `references/source-notes.md` for completeness and timestamp checks.
