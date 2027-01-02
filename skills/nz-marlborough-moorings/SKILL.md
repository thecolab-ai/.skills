---
name: nz-marlborough-moorings
description: "What Marlborough District Council's register says about a mooring in the Marlborough Sounds (Queen Charlotte, Pelorus, Kenepuru, Waikawa, Port Underwood): consent number, status and expiry date, water depth, swing circle radius, vessel length, tackle, block weight, club mooring and position. Look up by mooring number or consent number, or list moorings in a map box. Not for who holds a mooring, moorings for sale or free to use, marina berths (use marlborough-marina-prices) or other regions (northland-moorings, auckland-moorings)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "marlborough"
  thecolab.category: "transport"
  thecolab.source_owner: "Marlborough District Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://gis.marlborough.govt.nz/server/rest/services/OpenData/OpenData2/MapServer/14"
  thecolab.allowed_domains: "gis.marlborough.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Marlborough moorings

Reads the mooring layer that Marlborough District Council builds from its
[resource consent database](https://www.arcgis.com/home/item.html?id=d18320eb891c42c2ac5a18ba97d70576).
Run from this skill directory.

```bash
python3 scripts/cli.py lookup 1669 --json
python3 scripts/cli.py lookup --consent 071149
python3 scripts/cli.py search --bbox 174.27,-41.17,174.28,-41.16 --status active --json
python3 scripts/cli.py search --club --status active --format geojson
python3 scripts/cli.py summary
```

`lookup` takes one or more mooring numbers, or `--consent` with or without its part number (`071149.01` or `071149`).
`search` also has `--stern-tie` and `--limit` (50 unless raised, up to 5000). `--bbox` is west,south,east,north in WGS84
degrees. A search with no status or type reads all 3,700 or so records, which takes about 15 seconds.

## Reporting the answer

- Always give `consent_status`. The register keeps surrendered, expired, lapsed, cancelled and transferred
  consents. A null status means no status was read. Check `meta.incomplete` and `decision` (Processing, Refused or Withdrawn/Closed).
- Depths, lengths and radius are metres and weight is kilograms. They are details in the consent, **not a survey**. Do not
  use them to say that a boat fits, that a mooring is safe, or for navigation.
- A zero may mean "not recorded". A null means no usable value was read. `depth_note` marks records that
  show less water at high tide than at low tide.
- `expiry_date` is the consent's expiry day in New Zealand.
- `club_mooring` is a label. It gives nobody the right to use the mooring, and nothing here shows whether one is occupied or free.
- The layer also holds applicant and vessel names. This skill leaves them out. Do not go looking for the holder.
- The council says that the layer is rebuilt overnight, but it publishes no date (`data_date` is null). Give the retrieval time.

A number that is not on the register is exit code 2. When some of several are missing, they are in `meta.not_found`.
`meta.partial` is true when a value could not be read (`incomplete`) or the list was cut by `--limit` (`truncated`).
Other exit codes: 4 blocked or rate-limited, 5 unavailable, 6 layer changed.

Reuse: CC BY 4.0, attribute Marlborough District Council. Details are in [source notes](references/source-notes.md).
