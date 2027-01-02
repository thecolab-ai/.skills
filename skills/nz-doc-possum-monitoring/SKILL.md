---
name: nz-doc-possum-monitoring
description: "Look up what New Zealand's Department of Conservation (DOC) possum monitoring devices recorded: bite marks on chewcards and waxtags, or a possum in a monitoring trap, by national park or DOC region, night, date and plot, from 2011 to 2026. Use for 'did DOC's chewcards in Arthur's Pass show possums' or 'possum monitoring in the Eastern South Island in 2026'. Not for possum numbers, density or catch rates, pest control or 1080 operations, trapping by community groups, other predators such as stoats and rats, or sightings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Department of Conservation"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://api.gbif.org/v1/dataset/a7944eb7-727a-4a1c-9c7d-208bc9e53cb7"
  thecolab.allowed_domains: "api.gbif.org"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---
# DOC possum monitoring devices

Reads DOC's Possum Monitoring Data live from the [Global Biodiversity Information Facility](https://api.gbif.org/v1/dataset/a7944eb7-727a-4a1c-9c7d-208bc9e53cb7) (GBIF), where DOC publishes it. Run from the repository root.

```bash
python3 skills/nz-doc-possum-monitoring/scripts/cli.py devices --region "Eastern South Island" --year 2026 --json
python3 skills/nz-doc-possum-monitoring/scripts/cli.py devices --place "Fiordland National Park" --device trap --year 2012 --limit 50 --json
python3 skills/nz-doc-possum-monitoring/scripts/cli.py places arthur --json
```

- `devices` - one row for each device on each night. For how often possum signs were recorded, read the totals in `meta`, which cover every matching row.
- `places [TEXT]` - the parks and reserves with devices.

Both take `--place`, `--region`, `--year` (a year or a range such as 2020-2026) and `--device` (`chewcard`, `waxtag`, `trap` or `all`). `devices` also takes `--limit` (20 by default, 300 at most) and `--offset`. `--place` and `--region` take a full name or the start of any word in it. When several places fit, all are used and `meta.read_as` lists them. An unknown name is an error. Regions are DOC's own, such as Eastern South Island. Without `--json` the output is plain text.

## Reading the results

- **This is not a possum count.** One possum can bite several cards, and a card shows only that at least one came by. Do not give a rate, a density or a trend, or compare chewcards with traps.
- `outcome` has three values, and `result` gives DOC's own words:
  - `possum sign`: possum bite marks, a possum in the trap, or one that escaped.
  - `no possum sign`: the device was out and showed none. It may show another animal or unknown bite marks.
  - `no reading`: the device was not set or was lost. **It says nothing about possums.** Give this number with the others.
- `meta.records_by_status` counts the three outcomes directly when all rows are read. Above 300 records or when rows are skipped, it uses GBIF’s totals and treats unparseable statuses as no reading. They differ from GBIF's own page, which counts unset devices as "detected".
- `line_measured` is false when the whole line was not run, and `line_not_measured_reason` may say why.
- Traps were used from 2011 to 2015, waxtags in 2014 and 2015, and chewcards since 2015. Trap rows cover one night each, so the same trap has several rows.
- Each site is visited once in many years. A place with no rows in a year was usually not visited. `meta.latest_data` is the newest row that matches.
- `meta.order` is `newest first` when 300 rows or fewer match. Above that GBIF gives the newest year first, in no fixed order within the year. Narrow the filters to be sure of the latest.
- `observed` is the New Zealand date DOC gives. `plot`, `line` and `device_number` are DOC's codes.
- `partial: true` comes with `warnings` about rows or details that could not be read.

Coordinates, staff names and field notes are left out on purpose.

## Errors

Exit 2 is an unknown place, region, device or year, 4 blocked or rate limited, 5 a network failure and 6 a changed reply.

## Terms

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit DOC and give `meta.dataset.citation`, which holds the DOI. See [source notes](references/source-notes.md).
