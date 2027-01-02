---
name: au-national-museum
description: "Search the National Museum of Australia for objects by topic or object ID, with accession numbers, materials, dimensions and media rights. Excludes display status and image downloads."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "National Museum of Australia"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.nma.gov.au/object"
  thecolab.allowed_domains: "data.nma.gov.au,collectionsearch.nma.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# National Museum of Australia objects

From the skill folder, run one request per second at most.

```bash
python3 scripts/cli.py --query bicycle --media --limit 2 --offset 2
python3 scripts/cli.py --id 107894 --json
```

Search uses the Museum's text index. Matches can be outside the title.
After a verified zero, the CLI can try one alternative spelling with
accents removed, straight quotes and spaces for dashes. For example,
`Māori` can find `Maori`. Report both searches when `meta.alternate_query`
is present. Results and totals then refer to that spelling alone.
Use the alternative spelling directly for subsequent pages.
If the alternative request fails, report the verified zero for the original
spelling and the error for the alternative. Both URLs remain in the metadata.
Use the numeric object ID for exact lookup. The accession number is a
separate field. The media filter requires a linked media record and says
nothing about permission to reuse it.

Report the returned count and total. Search returns five records by default,
up to 20 with `--limit`. Repeat with `--offset` set to `next_offset` until
null. Results can move between requests. `paging_complete` means this
response covers every match. When `skipped_count` is positive, report the skipped
count and IDs (or offsets if IDs are missing). The next offset advances by
all source objects, including unreadable ones. A fully unreadable page
exits 6. Preserve the units in `extent.unitText`.
A null unit means the Museum gives no dimension unit. Keep the numbers
and state that the unit is unknown. Use `unitTextWeight` only for weight.
Missing details and display status are unknown. Read the Museum's
`description` and `physical_description` as catalogue text. Report
`dates` with their roles and original precision. When `dates_partial`
is true, the notice identifies objects with unreadable date entries.
They still count as returned objects and make the page partial. A date of work can
differ from the date photographed. `modified` and `latest_data` date
catalogue edits. Retrieval is UTC.

The Museum warns that records can contain outdated language and names or
images of deceased Aboriginal and Torres Strait Islander people.

© National Museum of Australia. The [API guide](https://github.com/NationalMuseumAustralia/Collection-API/wiki/Getting-started#copyright)
and record metadata specify [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).
The guide also mentions commercial use, which conflicts with the licence.
Attribute the Museum and confirm commercial permission before reuse.
Report rights separately for each media item. Unspecified media rights
mean all rights reserved. No images are downloaded.

See [source notes](references/source-notes.md).

A verified empty lookup exits 0. The source and retrieval time remain available even when no records are listed.
