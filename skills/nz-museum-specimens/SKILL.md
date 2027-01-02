---
name: nz-museum-specimens
description: "Search museum specimens at Te Papa and Auckland Museum in New Zealand: pressed plants, seaweeds, shells, insects, spiders, marine animals, birds, skins and eggs. Gives catalogue (accession) numbers, collection dates, type status such as holotype, and a link to the museum's own page. Use for 'does Te Papa or Auckland Museum have specimens of this species', looking up a number like AK392204, or listing type specimens. Not for art, taonga or history objects, wild sightings, conservation status, other museums, or a full count of what a museum holds."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Global Biodiversity Information Facility"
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
  thecolab.source_url: "https://api.gbif.org/v1/occurrence/search"
  thecolab.allowed_domains: "api.gbif.org"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---
# Te Papa and Auckland Museum specimens

Reads the two museums' specimen records live from the [Global Biodiversity Information Facility](https://api.gbif.org/v1/occurrence/search) (GBIF), where they publish them. Run from the repository root.

```bash
python3 skills/nz-museum-specimens/scripts/cli.py search "Eleusine indica" --json
python3 skills/nz-museum-specimens/scripts/cli.py accession AK392204 --json
python3 skills/nz-museum-specimens/scripts/cli.py types Mollusca --kind Holotype --museum tepapa --json
python3 skills/nz-museum-specimens/scripts/cli.py collections --json
```

- `search NAME` - specimens of a species, genus, family or larger group.
- `accession NUMBER` - the specimen with that catalogue number. Spaces and case do not matter. Keep the letters, such as `AK` or `SP`.
- `types [NAME]` - type specimens. `--kind` is `Holotype` unless set. An unknown kind is an error that lists the ones in use.
- `collections` - the collections each museum has put on GBIF, with record counts, licence and DOI.

The first three take `--museum tepapa|auckland|both`, `--limit` (20 by default, 300 at most) and `--offset`. The limit is for each museum. Without `--json` the output is plain text.

## Reading the results

- `meta.museums` holds the total matching at each museum. Quote those totals, not the number of rows returned. More rows come with `--offset` set to `next_offset`.
- **None listed does not mean none held.** The museums have only put part of their collections on GBIF. Te Papa publishes plants, molluscs and arthropods here, so its birds, fish and mammals are missing. Run `collections` to see what is covered. The counts there are not the size of a museum's collection.
- **Check how the name was read.** `meta.name` shows the taxon matched. An English or Māori common name can fit several species. If a genus has no specimens, the search also checks the last word of longer names. Check all names when the match says `part of a common name`. Give a more specific name if ambiguity remains. An old name is followed to its accepted one, given in `accepted_name`.
- GBIF returns each museum’s records separately. Check the dates before calling a specimen the newest. `collected` is the date as published. A date of 1 January on an old specimen may stand for the year alone.
- `type_status` can hold several values. It is empty when the specimen is not listed as a type.
- `museum_page` is the museum's own page. `record_changed` is when the museum changed the record, and `indexed` is when GBIF last read it.
- `partial: true` comes with `warnings`. It means a museum, a citation or a record could not be read. Give what is there and say what is missing.

Collectors' names, coordinates and collection places are left out on purpose. The museum page may show them.

## Errors

Exit 2 is an ambiguous or unknown name, type status or option, 4 blocked or rate limited, 5 a network failure and 6 a changed reply.

## Terms

The records are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Give the `citation` from the collection row or `meta.datasets`, which holds the DOI. See [source notes](references/source-notes.md).
