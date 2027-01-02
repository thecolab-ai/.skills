---
name: au-bulk-billing-practices
description: "Search Australian Government bulk billing GP map listings by postcode, address, suburb, clinic name or map area for personal use. Returns practice names, addresses, phones and websites where listed. Cannot confirm a specific service is bulk billed, program membership, costs or availability."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Department of Health, Disability and Ageing"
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
  thecolab.source_url: "https://www.health.gov.au/bulk-billing"
  thecolab.allowed_domains: "www.health.gov.au,healthgovau.github.io"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian bulk billing GP finder

Use the Department's [bulk billing map](https://www.health.gov.au/bulk-billing) to look up listed GP practices. The file gives no billing category, eligibility, fees, hours, appointments or incentive program flag. Never infer that a particular consultation will be free.

## Run

Use Python 3.10+ from the skill folder. No key required.

```sh
python3 scripts/cli.py --postcode 3340 --limit 2
python3 scripts/cli.py --postcode 4127 --json
python3 scripts/cli.py --bbox 141.91,-34.11,141.93,-34.10 --format geojson
```

Supply a case-insensitive substring of the practice name or address, an exact four-digit postcode (keep leading zeros), or an inclusive bounding box in west,south,east,north decimal degrees. Commas in postal addresses are optional. Combined filters must all match. Source order, default 20 results, maximum 100. JSON returns results and meta. GeoJSON returns a FeatureCollection with longitude first and the same meta.

When the query contains commas, the finder first looks for that punctuation within the other filters. If there are no such matches, it treats commas as spaces. This keeps a specific substring like `Medical, S` from being displaced by broader matches.

The `phone` and `website` fields are optional directory details in JSON and GeoJSON. Null means missing or unrecognised. Some sites are listed as bare domains. No contact details are followed or verified.

## Limits and rights

One [national download](https://healthgovau.github.io/public-data/healthdirect/gp-bb-finder.json) per call. Counts describe listings, including possible duplicates and unnamed entries. Name searches can miss unnamed entries. Report the returned and matched counts and any truncation. Paging complete means the single file was scanned. When `partial` is true, report `skipped_count` and `skipped`. Counts cover validated listings only. A miss with skipped records exits 6. It has no publication date or independent total, so freshness and coverage are unknown. Retrieval time is UTC. No match leaves availability unknown. Invalid queries or no match exit 2, blocked or rate limited 4, fetch failure 5, unexpected data 6.

© Commonwealth of Australia. The [Department's copyright terms](https://www.health.gov.au/using-our-websites/copyright) generally limit reproduction to unaltered personal or internal use, retaining notices and disclaimers. No commercial use without permission. Third-party material may require separate permission. No separate open licence verified for this directory.

See [source notes](references/source-notes.md) for directory checks and field coverage.

The Health Department’s robots.txt leaves the public directory page open to general crawlers.
