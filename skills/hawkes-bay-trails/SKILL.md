---
name: hawkes-bay-trails
description: "Search New Zealand Hawke’s Bay Trails notices for cycle trail closures, detours, maintenance and reopenings around Napier, Hastings and the coast. Covers Water Ride, Wineries Ride and other named trails in the council news. Historical articles included. No live access or safety assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "hawkes-bay"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Hawke's Bay Regional Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.hbtrails.nz/ride-our-trails/trail-news-and-alerts/"
  thecolab.allowed_domains: "www.hbtrails.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hawke’s Bay Trails notices

Read the [council’s Trail Alerts & News page](https://www.hbtrails.nz/ride-our-trails/trail-news-and-alerts/). Its [robots.txt](https://www.hbtrails.nz/robots.txt) disallows automated access to this path for named AI crawlers. Check that your use is allowed.

Run from the skill folder.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --search "East Clive"
```

- The list includes old news and newsletters in website order. Read the whole notice. Quote the dates and affected sections, including exceptions. Never infer current conditions, route safety or permission to enter.
- `--search` matches a phrase in the title, introduction or message, ignoring case and macrons. Area-wide and map-only restrictions can be missed. No match gives exit 2.
- `date_in_title` preserves day/month/year or written dates. A heading date can refer to an event. No consistent publication or page update timestamp is available. Times are local to New Zealand (Pacific/Auckland), retrieval UTC.
- Link to `article_url` and expand the item on the site to see any maps. This tool reads text only.

## Source and reuse

The [page disclaimer](https://www.hbtrails.nz/ride-our-trails/trail-news-and-alerts/) identifies copyright in portions of the material, including data and images. Credit Hawke’s Bay Regional Council. External material belongs to its respective providers. No open licence is stated and accuracy is not guaranteed.

See [source notes](references/source-notes.md). `scripts/provenance.py` supplies JSON metadata. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live page check.
