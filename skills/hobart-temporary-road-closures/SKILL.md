---
name: hobart-temporary-road-closures
description: "Read City of Hobart temporary street closures in Tasmania, including lane restrictions, recurring markets and waterfront events. Highlights inconsistent published dates. No live road status or route advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "hobart"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Hobart"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.hobartcity.com.au/Services/Parking-and-transport/Roads-and-public-infrastructure/Temporary-road-closures"
  thecolab.allowed_domains: "www.hobartcity.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hobart temporary road closures

Read the City of Hobart’s [temporary closure table](https://www.hobartcity.com.au/Services/Parking-and-transport/Roads-and-public-infrastructure/Temporary-road-closures)
for planned city street closures and recurring markets. It excludes
Pinnacle Road status and does not establish current conditions. Use
`tas-roadworks` for the state road report and `tas-road-closures` for police alerts.

```sh
python3 scripts/cli.py --search "Taste of Summer"
python3 scripts/cli.py --search "Elizabeth Street" --json
```

Search either column by fragment. `NYE` also finds New Year’s Eve. Omit the filter for all
notices. One notice may cover several streets. Retain the whole row with
all lane limitations and date warnings. Times are local to Australia/Hobart.

Keep both printed schedules if the separately linked waterfront page and
table differ. Do not repair dates or resolve conflicting times. The
waterfront text in metadata is context for that event only. JSON includes
the page links, UTC retrieval time, notice counts and paging completion.
`waterfront_page.maps` links the council maps by printed schedule. The
skill does not interpret images. If `meta.partial` is true, report
`skipped_count` and the notice positions, locations and reasons in `skipped`.
No update date given (`latest_data` is null).

A header without closure rows or a miss with skipped notices exits 6. Exit 2 for invalid input or a miss in a populated table, 4 blocked or limited, 5 network failure,
6 missing or changed data. See [source notes](references/source-notes.md).

[Council disclaimer](https://www.hobartcity.com.au/Council/About-Council/Governance-and-transparency/Website-disclaimer)
limits material to personal use. Direct reproduction in another form,
application, document or website requires express written consent.
Accuracy and continued validity are not guaranteed.
