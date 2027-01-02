---
name: nz-marlborough-food-premises
description: "Which food businesses Marlborough District Council lists as registered, and under which programme (food control plan or national programme 1, 2 or 3): cafes, restaurants, takeaways, food trucks, wineries and food makers in Blenheim, Picton, Renwick, Havelock, Seddon and the Sounds. Search by business name, street, town or map box. Use for \"is this Blenheim cafe registered with the council\". Not hygiene grades, inspection results, expiry dates or registration fees, and not other districts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "marlborough"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Marlborough District Council"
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
  thecolab.source_url: "https://gis.marlborough.govt.nz/server/rest/services/OpenData/OpenData2/MapServer/4"
  thecolab.allowed_domains: "gis.marlborough.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Marlborough food premises

Reads the food records on Marlborough District Council's
[food premise licence map](https://www.arcgis.com/home/item.html?id=971d8b0e1e2e4438af8c0925046c511d).
Run from this skill directory.

```bash
python3 scripts/cli.py search "pita pit" --json
python3 scripts/cli.py search bakery --address Blenheim
python3 scripts/cli.py search --address Picton --programme fcp --json
python3 scripts/cli.py search --bbox 173.99,-41.31,174.05,-41.26 --format geojson
python3 scripts/cli.py programmes --json
```

A search ignores case, macrons, apostrophes and a final "s". Every word must match, in any order.
`--programme` takes `fcp` (Food Control Plan), `np1`, `np2` or `np3` (National Programme levels 1 to 3).
`--bbox` is west,south,east,north in WGS84 degrees and tests the map position. `--limit` is 50 unless raised (up to 1000).

## Reporting the answer

- Say "listed by the council under a Food Control Plan". The map gives no grade, inspection result, expiry
  or start date, so do not say that a business is safe, current or compliant.
- **No match is not proof.** The business may be listed under a company name, or be registered with the
  Ministry for Primary Industries or another council. Try one distinctive word, then the street.
- Many mobile and market traders have the general address "Seymour Street Blenheim" (`address_note`).
  Some of them are mapped in Picton or elsewhere. Give the map position, not that address.
- To find what is in a town, use `--bbox` as well as `--address`, because the two can disagree.
- The same name can appear more than once, for separate records or sites. Do not merge them.
- The council says that the map is rebuilt overnight, but it publishes no date (`data_date` is null). Give the retrieval time.

`meta.partial` is true when a record has no name or type (`incomplete`), has no usable position
(`without_position`), or the list was cut by `--limit` (`truncated`). Camping grounds and funeral directors share
the map. They are left out and counted in `other_licence_types`. Exit codes: 2 bad input, 4 blocked or
rate-limited, 5 unavailable, 6 map changed.

Reuse: CC BY 4.0, attribute Marlborough District Council. Details are in [source notes](references/source-notes.md).
