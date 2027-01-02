---
name: nsw-intercity-platforms
description: "Look up NSW Intercity train platform records in Australia by station, platform, train set type and carriage count. Read the published alignment and cars on or off the platform. No live train identification or carriage advice."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=intercity-trains-short-platforms"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Intercity train platforms

Read the [Transport for NSW short platforms workbook](https://opendata.transport.nsw.gov.au/data/dataset/intercity-trains-short-platforms).
Run from this skill directory using Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py Wondabyne --set-type D --cars 10 --json
python3 scripts/cli.py Sandgate --platform 1
python3 scripts/cli.py "High Street" --platform 1 --set-type J --cars 4 --json
```

Search by exact station name ignoring case. A trailing “Station” is optional.
Omit filters for all configurations published for that station. Use the
returned platform number, set type **code** and maximum number of cars in
the consist to narrow the results. Keep rows for different lengths separate.

Always give the workbook date, retrieval time and source link. Report the
platform, set type, consist length, published alignment, maximum cars on
the platform and cars off it together. Counts are carriages. Current
applicability is unknown. This file cannot identify a particular service's
train, platform, usable doors or where to board or alight. Never turn
these figures into carriage instructions. No match means unknown.

Credit Transport for NSW. The [data licence](https://opendata.transport.nsw.gov.au/datalicence)
is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI and
trimmed fixtures reformat the records. See [source notes](references/source-notes.md).
