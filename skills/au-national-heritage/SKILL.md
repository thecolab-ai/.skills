---
name: au-national-heritage
description: "Look up Australia's National Heritage List by name, place ID, state or class. Shows public register dates and source statuses including nominations. Excludes state registers, addresses, boundaries and confidential locations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Australian Government Department of the Environment"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://gis.environment.gov.au/gispubmap/rest/services/ogc_services/National_Heritage_List/FeatureServer/0"
  thecolab.allowed_domains: "gis.environment.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian National Heritage List

Find public place records from the [Australian Government's National Heritage List layer](https://gis.environment.gov.au/gispubmap/rest/services/ogc_services/National_Heritage_List/FeatureServer/0). Quote the status exactly. A nomination or “Within listed place” can appear alongside a listed place. Use `--listed` for the exact “Listed place” label.

```sh
python3 scripts/cli.py --name "Australian Alps" --state ACT --listed
python3 scripts/cli.py --id 105738 --json
python3 scripts/cli.py --name "Blue Mountains" --kind Natural
```

All filters combine. Omit them to read all public place IDs. Names match substrings, ignoring case, accents, quote marks and dash variants. Use a state name or published code (including EXT), or a class of Natural, Historic or Indigenous. Filtering by state retains the whole place and its other state records. Counts refer to distinct place IDs and underlying map features separately. Requests omit geometry and addresses.

`source_links` contains distinct department links from the matching features. Some point to the general list. They are returned without fetching.

Return `register_date` as supplied, with null meaning unknown. Feature update dates can precede registration. `meta.latest_data` is the newest feature update among all usable records in the layer. Dates use the source's midnight UTC values. Retrieval time is UTC. The layer can lag decisions. No claim about legal status beyond what the record says. No match cannot establish absence from other registers.

If `meta.skipped_count` is present, name the omitted features from `meta.skipped_records`. States and place totals may be incomplete. An unmatched query with skipped features exits 6.

A verified empty layer succeeds. Exit 2 means invalid input or no match in a populated layer, 4 blocked or rate limited, 5 fetch failure and 6 changed or incomplete data.

The [service](https://gis.environment.gov.au/gispubmap/rest/services/ogc_services/National_Heritage_List/FeatureServer) credits Australian Government Department of the Environment, 2016. Its [licence field](https://gis.environment.gov.au/gispubmap/rest/services/ogc_services/National_Heritage_List/FeatureServer/info/iteminfo?f=json) is blank. Attribute the department and check permission before reuse including commercial use. See [source notes](references/source-notes.md).
