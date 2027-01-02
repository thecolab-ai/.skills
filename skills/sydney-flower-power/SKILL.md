---
name: sydney-flower-power
description: "Check Flower Power garden centre addresses and separate landscaping hours around Sydney, Australia, plus Ashtonfield NSW, by branch, suburb or postcode. Personal non-commercial use only. No live opening, holiday confirmation or stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "sydney"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Flower Power"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.flowerpower.com.au/storelocator/"
  thecolab.allowed_domains: "www.flowerpower.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Flower Power garden centres

Look up a branch, suburb or four-digit postcode in the NSW directory.
The query must match a whole name (case insensitive). Penrith appears
under the suburb Orchard Hills. Omit the query to list all centres.
The site can refuse cloud servers. Use a home connection and leave
at least ten seconds between requests per robots.txt.

```bash
python3 skills/sydney-flower-power/scripts/cli.py Glenhaven --json
python3 skills/sydney-flower-power/scripts/cli.py "Orchard Hills"
python3 skills/sydney-flower-power/scripts/cli.py 2323
```

Include the address, branch link and separate Garden Centre and Landscape
schedules. Null Landscape hours mean unknown. All times use Australia/Sydney
including daylight saving. These are regular weekly listings. Holiday changes,
current opening and hours of third-party businesses are unknown.

Use `--json` for meta and results. Meta includes directory URL, retrieval time
in UTC, directory_total and matching total. The directory uses one page and
supplies no revision date. Invalid or unmatched queries exit 2, blocked
or rate limited requests 4, network failures 5 and changed schedules or
incomplete lists 6.

[Website terms](https://www.flowerpower.com.au/website-terms) section 3
limits access and viewing to personal, non-commercial use. © Flower Power
PTY LTD. No other use rights assumed. See [source notes](references/source-notes.md).
