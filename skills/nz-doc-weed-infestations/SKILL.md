---
name: nz-doc-weed-infestations
description: "Look up weed infestations recorded by New Zealand's Department of Conservation (DOC) on public conservation land since 2014: which weeds, in which reserve or park, on what date, how big the recorded area was, plant counts, flowering and fruiting. Use for 'what weeds has DOC found in my local reserve', or where DOC has recorded gorse, broom, pampas, wilding pines or old man's beard. Not for council or private land, pest plant rules, how to kill weeds, identifying a plant, current spray operations, or proof that a weed is gone."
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
  thecolab.source_url: "https://api.gbif.org/v1/dataset/81a36a1d-d504-4123-88c7-bb7f1fa2c123"
  thecolab.allowed_domains: "api.gbif.org"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---
# DOC weed infestation records

Reads DOC's Weed Infestation Data live from the [Global Biodiversity Information Facility](https://api.gbif.org/v1/dataset/81a36a1d-d504-4123-88c7-bb7f1fa2c123) (GBIF), where DOC publishes it. Run from the repository root.

```bash
python3 skills/nz-doc-weed-infestations/scripts/cli.py places rangitoto --json
python3 skills/nz-doc-weed-infestations/scripts/cli.py infestations --place "Rangitoto Island Scenic Reserve" --json
python3 skills/nz-doc-weed-infestations/scripts/cli.py infestations --species "old man's beard" --region "Lower North Island" --year 2020-2026 --json
python3 skills/nz-doc-weed-infestations/scripts/cli.py species --place "Mana Island" --json
```

- `infestations` - dated records. See `meta.order` for sorting. Filters are `--place`, `--region`, `--species`, `--year`, `--limit` (20 by default, 300 at most) and `--offset`.
- `species` - every weed recorded, with its number of records. Takes `--place`, `--region` and `--year`.
- `places [TEXT]` - the reserves and parks with records. Takes the same filters as `infestations`.

`--place` and `--region` take a full name or the start of any word in it. When several places fit, all are used and `meta.read_as` lists them. An unknown name is an error. Regions are DOC's own, such as Eastern South Island, not council regions. Without `--json` the output is plain text.

## Reading the results

- **Say how old the local records are.** The dataset is published once a year and runs to September 2026, but one reserve's newest record can be years older. `meta.latest_data` is the newest record that matches, and `records_by_year` shows the spread.
- **`area_of_interest_m2` is not the area covered by weeds.** It is the size of the area DOC was looking at.
- **`not detected` does not mean the weed is gone.** None was seen at that visit.
- One place can have many records of the same weed, from different sites and visits. Do not add up areas or plant counts.
- `measurements` holds what DOC noted, in its own labels, such as `adult plants` or `juvenile percentage cover`. Most records have only the area. A missing measurement is unknown, not zero.
- `observed` is New Zealand time as published. Some times fall in the middle of the night, so rely on the date.
- **Check `meta.read_as.species`.** A scientific name is safest. A common name must have its apostrophes, and `part of a common name` means the match was loose.
- Some plants listed are New Zealand natives growing where DOC does not want them.
- `meta.order` is `newest first` when 300 records or fewer match. Above that GBIF gives the newest year first, in no fixed order within the year. Narrow the filters to be sure of the latest.
- A status GBIF could not interpret is unknown. For up to 300 matches the totals also separate those records. Larger totals use GBIF’s own status counts.
- `partial: true` comes with `warnings` about records or details that could not be read.

Coordinates, staff names and DOC's free-text notes are left out on purpose.

## Errors

Exit 2 is an unknown place, region, species or year, 4 blocked or rate limited, 5 a network failure and 6 a changed reply.

## Terms

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit DOC and give `meta.dataset.citation`, which holds the DOI. See [source notes](references/source-notes.md).
