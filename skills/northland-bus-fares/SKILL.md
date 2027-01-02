---
name: northland-bus-fares
description: "Look up Northland bus fares in New Zealand from BusLink, by service and fare row, including Whangārei CityLink, SchoolLink, Hikurangi, Bream Bay, Hokianga, Mid North and Far North routes. No trip planning, eligibility decisions or calculated prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.category: "transport"
  thecolab.source_owner: "Northland Regional Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.buslink.co.nz/fare-information"
  thecolab.allowed_domains: "www.buslink.co.nz, www.nrc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland Bus Fares

From this skill folder, select one fare page. Optionally supply part of a
row label with `--row` (case and macron insensitive).

```bash
python3 scripts/cli.py citylink --json
python3 scripts/cli.py bream-bay --row Waipu
python3 scripts/cli.py mid-north-3 --row Kaikohe --json
python3 scripts/cli.py pukenui --json
```

| Service | Fare page |
| --- | --- |
| `citylink` | Whangārei CityLink and SchoolLink, including the general BusLink concession notes |
| `hikurangi` | Hikurangi via Te Kamo |
| `bream-bay` | Kaiwaka to Whangārei |
| `hokianga` | Omapere/Opononi to Kaikohe |
| `mid-north-2` | Kaikohe to Kerikeri/Waipapa |
| `mid-north-3` | Kaikohe to Waipapa via Waitangi |
| `mangonui`, `ahipara`, `pukenui` | Separate Far North Link services to Kaitaia |

Keep row and column labels, NZD amounts, payment conditions, concessions
and warnings together. The Mid North tables use place names on both axes.
Blank or dash cells return null (unknown). Never infer a return price, a
direction, a discount amount or eligibility. Times are Pacific/Auckland.
A route page may omit payment details or conditions given on the
[general page](https://www.buslink.co.nz/fare-information).

Tables are undated. Include the UTC retrieval time and source link.
`meta.total` counts matching rows and `listed` counts rows on the page.
When `meta.partial` is true, report `skipped_count` and the row names
in `skipped`. An unmatched filter on a partial table exits 6.
No Kaitaia town fares, timetables, bookings or live service updates.
See [source notes](references/source-notes.md).

© [Northland Regional Council](https://www.nrc.govt.nz/).
Under the [copyright terms](https://www.buslink.co.nz/copyright),
NZ government and local government agencies and non-commercial organisations
may reproduce material accurately in context, acknowledging the source
and copyright. Include a live link to [https://www.nrc.govt.nz/](https://www.nrc.govt.nz/).
Commercial organisations, businesses and trade organisations require
permission. Third-party documents and protected marks may have separate
restrictions. MIT applies to the code.
