---
name: act-park-alerts
description: "Check Parks ACT alerts for Canberra, Australia parks, reserves, swimming areas, forests and campgrounds by place. Returns closure wording, access changes and advertised dates. No real-time safety or access determination."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Parks ACT"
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
  thecolab.source_url: "https://www.parks.act.gov.au/before-you-go/alerts"
  thecolab.allowed_domains: "www.parks.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT park alerts

Run from the skill folder. The site's robots.txt specifies a three-second
crawl delay. Leave at least three seconds between calls. Match a place heading,
date label (such as "until further notice") or notice text by
case-insensitive substring. Omit the filter for the whole unpaged list.

```bash
python3 scripts/cli.py --place "West Trig"
python3 scripts/cli.py --place "Tidbinbilla" --json
```

- Report the matching and listed counts and any warning about skipped notices or badge discrepancies. Retain the place, full notice,
  date wording, exceptions and source links. A notice may be repeated
  under several places. Check the context of a text match.
- A date label may cover several shorter closures. A null label means
  there is no separate date heading. Check dates within the notice too.
  Date searches match the printed wording only. They do not test whether
  a day falls inside a closure period.
  Times are local to Canberra (Australia/Sydney, AEST or AEDT).
- Report the UTC retrieval time. No reliable notice update time is given.
  Old and scheduled notices may appear. No match leaves access unknown.
  Parks ACT lists other sources separately for fire bans, burns, roads,
  national land, Tidbinbilla and water quality. These are outside coverage.

[Alerts](https://www.parks.act.gov.au/before-you-go/alerts) from Parks ACT.
© Australian Capital Territory. [Copyright terms](https://www.parks.act.gov.au/copyright)
specify CC BY 4.0 with exceptions for images, recordings, branding and
third-party content. This lookup filters and reformats notices.

See [source notes](references/source-notes.md).
