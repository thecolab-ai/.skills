---
name: nz-volcano-soil-gas
description: "Soil gas surveys at New Zealand volcanoes and geothermal areas: where GeoNet scientists measured carbon dioxide (CO2), hydrogen sulphide (H2S) or methane coming through the ground, and the readings and ground temperatures they recorded. Covers Tongariro, Ngauruhoe, Ruapehu, Taupō, Rotorua, Ōkataina, Moutohorā/Whale Island, Raoul and Motutapu, 2002 onward. Occasional field surveys only. No live gas levels, plume data, Whakaari surveys or safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "GeoNet (Earth Sciences New Zealand)"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://github.com/GeoNet/data/tree/main/soil-gas"
  thecolab.allowed_domains: "raw.githubusercontent.com,github.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ volcano soil gas surveys

Read [GeoNet's field surveys](https://github.com/GeoNet/data/tree/main/soil-gas) of gas escaping through the ground at New
Zealand volcanoes and geothermal areas.

```bash
python3 skills/nz-volcano-soil-gas/scripts/cli.py surveys --place Tongariro
python3 skills/nz-volcano-soil-gas/scripts/cli.py surveys --from 2020-01-01 --json
python3 skills/nz-volcano-soil-gas/scripts/cli.py survey Tongariro-EastWestTransectOuter_2026-01-07 --highest co2 --limit 10
python3 skills/nz-volcano-soil-gas/scripts/cli.py survey MoutohoraWhaleIsland_2025-01-29 --json
```

1. `surveys` lists surveys, newest first, by place and New Zealand date. The list is built in and was checked on the date
   in `notes`. Newer surveys may exist in GeoNet's folder.
2. `survey NAME` reads that survey's measurements. `--highest co2|h2s|ch4|temperature` sorts them. It returns 30 unless
   `--limit` is given. Read `total` and `truncated`.

## Reporting

- Give the survey place and date with every reading. These are single field visits, often years apart. They are not
  current conditions.
- Gas readings are flux in grams per square metre per day (g/m2/day). They are not concentrations in the air and cannot
  show if it is safe to breathe there.
- Ground temperature is in degrees C at about 10 cm depth.
- Null means not measured. Zero means measured with no gas found.
- Read `remarks`. They mark words printed in place of a number and temperatures that look wrong in the source.
- Coordinates are NZTM2000 metres, not latitude and longitude. The `map` link shows the points.
- Measurement numbers belong to one survey. Surveys of one place did not use the same spots, so do not compare
  single points between years.
- If `partial` is true, name the rows in `skipped`.

Not covered: Whakaari/White Island, gas plumes, fumaroles and live sensors. For volcano status use `geonet-nz`.

Credit GeoNet. The data is under [Creative Commons Attribution 3.0 New Zealand](https://www.geonet.org.nz/policy).

Exit codes: 2 bad input or unknown survey, 4 blocked or rate limited, 5 network failure, 6 the source changed.

`scripts/source.py` reads the files and `scripts/provenance.py` builds the output. `scripts/test_contract.py` runs offline
with `scripts/offline.py`. `scripts/smoke_test.py` also checks a live file. See
[source notes](references/source-notes.md).
