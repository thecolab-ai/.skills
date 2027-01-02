---
name: nz-doc-pellet-monitoring
description: "Look up New Zealand Department of Conservation (DOC) pellet surveys for deer, goats and other ungulates, and for rabbits and hares: whether droppings were found in a national park or conservation area, the survey date, pellet counts, plots with pellets and plots searched, 2011 to 2026. Use for 'what did DOC's pellet surveys find in Fiordland' or 'has DOC found rabbit or hare pellets in Pisa Conservation Area'. Not for numbers of animals, which kind of deer or goat it was, hunting areas and permits, possums, private farmland, or pest control operations."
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
  thecolab.source_url: "https://api.gbif.org/v1/dataset/1d46cc3e-31a2-40b6-bdaf-db20c4ab2967"
  thecolab.allowed_domains: "api.gbif.org"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---
# DOC pellet surveys: ungulates, rabbits and hares

Reads two DOC monitoring datasets live from the [Global Biodiversity Information Facility](https://api.gbif.org/v1/dataset/1d46cc3e-31a2-40b6-bdaf-db20c4ab2967) (GBIF), where DOC publishes them. Run from the repository root.

```bash
python3 skills/nz-doc-pellet-monitoring/scripts/cli.py ungulates --place "Fiordland National Park" --year 2026 --json
python3 skills/nz-doc-pellet-monitoring/scripts/cli.py rabbits-hares --place "Pisa Conservation Area" --json
python3 skills/nz-doc-pellet-monitoring/scripts/cli.py rabbits-hares --animal hare --region "Eastern South Island" --year 2025-2026 --json
python3 skills/nz-doc-pellet-monitoring/scripts/cli.py places molesworth --survey rabbits-hares --json
```

- `ungulates` - one row for each site and date.
- `rabbits-hares` - up to four rows for each site and date: two animals, each by two methods. `--animal` is `rabbit`, `hare` or `both`.
- `places [TEXT]` - the parks and reserves surveyed. `--survey` picks the dataset.

All take `--place`, `--region` and `--year` (a year or a range such as 2020-2026). The first two also take `--limit` (20 by default, 300 at most) and `--offset`. `--place` and `--region` take a full name or the start of any word in it. When several places fit, all are used and `meta.read_as` lists them. An unknown name is an error. Regions are DOC's own, such as Southern South Island. To cover both datasets, run both commands. Without `--json` the output is plain text.

## Reading the results

- **These are droppings, not animals.** Never give a pellet count as a number of animals. Do not add up rows.
- **Ungulates are one group here.** Deer, goats, tahr, chamois and others are not told apart. Do not name an animal.
- **Three answers look alike:**
  - `not detected` with `plots_searched` set: that many plots were searched and no pellets were recorded.
  - `not detected` with `plots_searched` null: DOC gave no plot numbers, so the site may not have been searched. `note` says so.
  - No rows: no matching survey is published here.
- Rabbit and hare rows with a `plot_radius_m` of 1 only say found or not found. The counts are in the 0.18 m rows. Keep the two methods apart.
- `pellets`, `plots_with_pellets` and `pellet_index` are null when nothing was found or nothing was published. Say "none recorded", not 0.
- Give `plots_searched` and `effort_pct` with any count. Where a count is published without the number of plots searched, give the count and say the number of plots is unknown. Some sites could not be searched in full.
- Surveys are spread over years. `meta.latest_data` is the newest row that matches, and `records_by_year` shows the spread.
- `site` is DOC's plot code. `observed` is the New Zealand date of the survey.
- `meta.order` is `newest first` when 300 rows or fewer match. Above that GBIF gives the newest year first, in no fixed order within the year.
- `partial: true` comes with `warnings` about rows or details that could not be read.

Coordinates and staff names are left out on purpose.

## Errors

Exit 2 is an unknown place, region, animal or year, 4 blocked or rate limited, 5 a network failure and 6 a changed reply.

## Terms

Both datasets are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit DOC and give `meta.dataset.citation`, which holds the DOI. See [source notes](references/source-notes.md).
