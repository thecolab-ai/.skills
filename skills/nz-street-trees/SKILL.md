---
name: nz-street-trees
description: "Look up what trees the council has recorded on a street, in a park or near an address in Christchurch or Wellington, New Zealand: species, how many of each, height, age class, condition and last recorded visit. Use for 'what tree is outside my house', 'what are the trees on my street' or 'where are the ginkgos in Wellington'. Council records only: not trees on most private land, not tree protection rules, not pruning or removal requests, and no other city."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,wellington"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Christchurch City Council and Wellington City Council"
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
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/Tree/FeatureServer/0"
  thecolab.allowed_domains: "gis.ccc.govt.nz,gis.wcc.govt.nz,www.arcgis.com,data-wcc.opendata.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ street trees

Trees that Christchurch City Council and Wellington City Council have recorded on
streets and in parks. Run from the repository root.

```bash
python3 skills/nz-street-trees/scripts/cli.py --council christchurch --street "Whitburn Avenue" --json
python3 skills/nz-street-trees/scripts/cli.py --council christchurch --address "53 Hereford Street" --radius 100 --json
python3 skills/nz-street-trees/scripts/cli.py --council wellington --address "11 Parsons Glen, Karori" --json
python3 skills/nz-street-trees/scripts/cli.py --council wellington --street "The Terrace" --species "Metrosideros excelsa" --json
python3 skills/nz-street-trees/scripts/cli.py --council christchurch --species "ginkgo" --limit 50 --page 2 --json
python3 skills/nz-street-trees/scripts/cli.py --council wellington --lat -41.2865 --lon 174.7762 --radius 150 --format geojson
```

- `--council` is required: `christchurch` or `wellington`. No other council here.
- `--street` takes the full name. In Christchurch it also takes a park, such as
  "Hagley Park South". An unknown name is an error that lists sites with that word.
  Wellington has streets only, and the same street name can be in two suburbs, so
  check `suburb`.
- `--species` matches the published name. Christchurch gives scientific and common
  names. Wellington gives scientific names only: pōhutukawa is `Metrosideros
  excelsa`. Alone, it lists the whole city, page by page.
- Place: `--address`, `--lat` with `--lon`, or `--bbox west,south,east,north`.
  `--radius` is up to 1000 metres, default 50. Results come nearest first.

## Reading the answer

- `by_species` counts every matching tree, not only the page shown. It is left out
  when `--species` is used alone.
- **Christchurch trees recorded as `Removed` or `Stump` are hidden** and counted in
  `removed_or_stump_hidden`. Use `--include-removed` to list them.
- **Wellington's list has not had a new visit since July 2024**, and most of its
  trees have no visit date. The answer carries a `STALE` warning. Say so.
- Heights, ages and condition are from `last_observed`, sometimes twenty years ago.
  They are not a safety check. Null means not recorded or not published there.
- **No match does not mean no tree.** Some records name no street, so for "the tree
  outside my house" use `--address`. The tree in the answer is the nearest recorded
  one, which may not be the one that the person can see.
- `protection` is the register's own label. It does not say what may be done to a
  tree. Send people to the council before any work.
- Heights and spreads are in metres. Dates are New Zealand dates.

Data: [Christchurch City Council, Tree (OpenData)](https://www.arcgis.com/home/item.html?id=0c557c04453e435ba1e50389db0ede90)
and [Wellington City Council open data](https://data-wcc.opendata.arcgis.com/), both
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the council used.
See [references/source-notes.md](references/source-notes.md) for fields and limits.
