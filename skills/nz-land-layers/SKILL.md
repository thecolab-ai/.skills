---
name: nz-land-layers
description: "Look up basic land facts at a New Zealand point: national soil drainage class, mapped land use in 1989 and 2020, and the nearest mapped river, each with its source, scale, date and licence. Use for is this land well drained, was it in forest in 1990, dairy or non-dairy grazing, which stream is closest. Not for slope or elevation (use nz-stac), detailed soil maps (S-map), land use capability, erosion class, titles or owners."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Manaaki Whenua, Ministry for the Environment and LINZ"
  thecolab.source_type: "mixed"
  thecolab.auth: "none"
  thecolab.access_mode: "public-ArcGIS-REST-and-ZIP-range"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "drainage layer kept until deleted; others none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://datastore.landcareresearch.co.nz/dataset/nzenvds"
  thecolab.allowed_domains: "datastore.landcareresearch.co.nz,arcgis.mfe.govt.nz,services.arcgis.com,data.mfe.govt.nz,data.linz.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Land Layers

Three open national layers at one mainland point. No key.

## Commands

Run from the repository root.

```bash
python3 skills/nz-land-layers/scripts/cli.py point --lon 168.44 --lat -46.16 --json
python3 skills/nz-land-layers/scripts/cli.py point --lon 173.92 --lat -35.98 --layer river --river-radius 3000 --json
python3 skills/nz-land-layers/scripts/cli.py sources --json
```

`--layer` takes `drainage`, `land-use` or `river`, and can be repeated. The
first drainage lookup downloads one 10.7 MB national layer and keeps it in
`~/.cache/thecolab-skills/nz-land-layers/` (or under `XDG_CACHE_HOME`). Later
lookups reuse that copy, and `retrieved_at` keeps its original download time.

## Reading the answer

Each layer is its own record with `status`, `source_url`, `scale`, `data_date`,
`licence` and `caution`. Pass the scale and date on with the value.

| Layer | What it gives | Scale and date |
|---|---|---|
| `drainage` | Class 1 (very poor) to 5 (good) | 100 m grid, modelled, 2002 |
| `land-use` | Class and subclass in 1989 and 2020 | Nominal at 31 December each year |
| `river` | Nearest river, nearest named waterway, nearest canal or drain | 1:50,000 lines, names at December 2018 |

- **Drainage is a first look only.** A 100 m cell covers a whole hectare. The
  Southland example reads 5 (good), while the council's 1:50,000 survey records
  slow permeability there. Never use it to settle a paddock question.
- **Drainage 0 means unknown.** It comes back as `status: unknown` with a null
  class. The source names only classes 1 and 5, so 2 to 4 are described by their
  place on the scale.
- **Land use is mapped for greenhouse gas reporting.** It is not current use,
  and does not show whether land qualifies for carbon credits. The 1989 subclass
  is often `Unknown`.
- **Rivers** are measured in a straight line to the mapped line, not the bank.
  Many are unnamed, and small streams are often missing.
  `none_mapped_within_radius` does not mean there is no water nearby.
- If one layer cannot be read, its status is `unavailable`, `meta.complete` is
  false, and the others are still returned. Treat the missing one as unknown.

## Left out on purpose

- S-map, Fundamental Soil Layers and land use capability: their licences bar
  passing the data on or using it commercially.
- The MPI erosion layer: it states no reuse licence.
- Parcels, title references and owner names.
- Slope and elevation: use `nz-stac`.

## Terms

All three layers are CC BY 4.0, which allows commercial use with attribution:
[NZEnvDS](https://datastore.landcareresearch.co.nz/dataset/nzenvds),
[LUCAS 2020](https://data.mfe.govt.nz/layer/117733-lucas-nz-land-use-map-2020-v005/),
[LINZ river lines](https://data.linz.govt.nz/layer/103632-nz-river-name-lines-pilot/).

See [references/source-notes.md](references/source-notes.md) for fields, checks
and evidence. Verify with `scripts/test_contract.py` (offline) and
`scripts/smoke_test.py` (offline plus one live point).
