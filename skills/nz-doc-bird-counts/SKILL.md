---
name: nz-doc-bird-counts
description: "Look up New Zealand Department of Conservation (DOC) five-minute bird counts: which birds were seen and heard at a monitoring station, how many, on what date, and in which national park or reserve, from 2011 to 2026. Takes common or Māori names such as tūī, bellbird, kererū, kea or rifleman. Use for 'what did DOC see and hear in its 2026 tūī counts' or 'which birds has DOC recorded in Fiordland'. Not for population sizes, trends, threat status, birdwatchers' sightings (eBird, iNaturalist), garden bird surveys, or where to go to see a bird."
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
  thecolab.source_url: "https://api.gbif.org/v1/dataset/a4c15391-5442-4baa-9bd6-c4d016810a49"
  thecolab.allowed_domains: "api.gbif.org"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---
# DOC five-minute bird counts

Reads DOC's 5 Minute Bird Count Data live from the [Global Biodiversity Information Facility](https://api.gbif.org/v1/dataset/a4c15391-5442-4baa-9bd6-c4d016810a49) (GBIF), where DOC publishes it. Run from the repository root.

```bash
python3 skills/nz-doc-bird-counts/scripts/cli.py counts --species tūī --year 2026 --json
python3 skills/nz-doc-bird-counts/scripts/cli.py counts --place "Tongariro National Park" --year 2025-2026 --limit 50 --json
python3 skills/nz-doc-bird-counts/scripts/cli.py species --place fiordland --json
python3 skills/nz-doc-bird-counts/scripts/cli.py places kahurangi --json
```

- `counts` - one row for each species in each count. See `meta.order` for sorting. Filters are `--species`, `--place`, `--region`, `--year`, `--limit` (20 by default, 300 at most) and `--offset`.
- `species` - every bird recorded, with its number of rows. Takes `--place`, `--region` and `--year`.
- `places [TEXT]` - the parks and reserves with counts. Takes the same filters as `counts`.

`--place` and `--region` take a full name or the start of any word in it. When several places fit, all are used and `meta.read_as` lists them. An unknown name is an error. Regions are DOC's own, such as Western South Island. Without `--json` the output is plain text.

## Reading the results

- **Never add the counts up, average them or turn them into a population or a trend.** DOC says they should not be summed or used to infer abundance. The same bird can be counted at several stations.
- `outcome` tells three different things apart:
  - `recorded`: this species was seen or heard.
  - `counted, no species recorded`: someone counted for five minutes and recorded no bird. `birds_counted` is 0.
  - `station not measured`: nobody counted, and `not_measured_reason` may say why. This is not a zero.
- `heard` and `seen` are DOC's split. At many stations DOC split the count by distance instead, in `near`, `far`, `very_far` and `distance_unknown`. A null means that number was not published, not zero. `birds_counted` is DOC's total for the row.
- Filtering by species leaves out counts that did not find it. So it cannot show how often a bird was missed.
- `records_by_status` is GBIF's own flag. Use `rows_with_a_bird`, `counts_of_zero` and `stations_not_measured` instead. Above 300 rows these totals use GBIF’s flags and assume that a non-detection with no quantity means the station was not measured.
- Each site is now visited about every ten years. A place with nothing in a year was usually not visited. `meta.latest_data` is the newest row that matches.
- **Check `meta.read_as.species`.** `part of a common name` means the match was loose and may take in other birds. A species includes its subspecies.
- `meta.order` is `newest first` when 300 rows or fewer match. Above that GBIF gives the newest year first, in no fixed order within the year. Narrow the filters to be sure of the latest.
- `observed` is New Zealand time. `plot` and `station` are DOC's codes for the site.
- `partial: true` comes with `warnings` about rows or details that could not be read.

Coordinates, staff names and field notes are left out on purpose.

## Errors

Exit 2 is an unknown species, place, region or year, 4 blocked or rate limited, 5 a network failure and 6 a changed reply.

## Terms

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit DOC and give `meta.dataset.citation`, which holds the DOI. See [source notes](references/source-notes.md).
