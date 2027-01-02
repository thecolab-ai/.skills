---
name: nz-waimakariri-water-nitrates
description: "Look up nitrate levels in Waimakariri council drinking water (north Canterbury): newest and past nitrate-N samples since 2022 for each bore and treatment plant supplying Rangiora, Kaiapoi, Woodend, Pegasus, Oxford, Mandeville, Ohoka, Cust, West Eyreton, Waikuku Beach, Summerhill, Poyntzs Road and Garrymere, with sample date and the limit the council lists. No private wells, rivers, other contaminants, Christchurch or other districts, and no safety or health advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "waimakariri"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Waimakariri District Council"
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
  thecolab.source_url: "https://gisservices.waimakariri.govt.nz/arcgis/rest/services/3Waters/Water_Supply_Serviced_Area_Nitrate_Reporting/MapServer"
  thecolab.allowed_domains: "gisservices.waimakariri.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Waimakariri drinking-water nitrates

```bash
python3 scripts/cli.py latest Rangiora --json
python3 scripts/cli.py latest --json
python3 scripts/cli.py history Kaiapoi --place "Rugby Park" --json
python3 scripts/cli.py history Garrymere --from 2026-08-01 --to 2026-08-31
python3 scripts/cli.py schemes
```

One table from Waimakariri District Council, with samples from August 2022 on. Samples are
normally monthly.

- `latest` gives the newest sample from every bore or treatment plant of a supply. Dates differ
  between places, so give the date with each value.
- `history` gives samples in date order: one year unless `--from` and `--to` say otherwise.
- Values are nitrate as nitrogen (`Nitrate-N`) in `g/m3`, which is the same as mg/L. Do not
  compare them with figures given as nitrate (NO3) without saying so.
- `mav_listed_by_council` is the maximum acceptable value in the council's own column. The skill
  passes it on and gives no view on safety or health.
- Samples are from a bore or treatment plant, not from a tap. A supply can have several places.
  Give them all, and do not average them.
- One place can have two samples on one day. Garrymere has 0.48 and 4.4 on 3 August 2026. Both
  are returned, because the source does not say which is right.
- West Eyreton Bore 1 is listed under West Eyreton, Summerhill and Poyntzs Road. That is one bore.
- The letters and `*` in some bore names are the council's. It does not explain them here.
- An empty `results` means no sample in the dates asked for. An `OLD` warning means nothing newer
  than 90 days is listed for that sampling place. `partial: true` names the rows that could not be read.

It covers council supplies only, not private wells. For rivers and groundwater use `lawa-nz`. For
supplier and compliance records use `drinking-water-register-nz`.
See [source notes](references/source-notes.md).

## Reuse

[CC BY 4.0](https://www.arcgis.com/home/item.html?id=1bf2d451cd0647cfbeccda1ab6cb35b4). Credit
Waimakariri District Council.
