---
name: nz-postie
description: "Find Postie store hours in New Zealand by town, suburb, branch, street or mall. Includes published Christmas and holiday hours, street address, listed phone and store link. No live open status, inventory or purchases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Postie"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.postie.co.nz/stores/all"
  thecolab.allowed_domains: "www.postie.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Postie store hours

From this directory, look up the hours Postie lists for a branch or town.

```sh
python3 scripts/cli.py Rolleston
python3 scripts/cli.py Onehunga --json
python3 scripts/cli.py "Horomatangi Street" --json
```

Searches branch, suburb, city and address by substring, ignoring punctuation,
spaces, case and accents. Excludes closure text from address searches.
Omit the query to read the whole unpaged directory. Counts are listings.
Two listings may share an address, and some show closure notices. Read the
address or notice before reporting hours or a listed `phone`. Use `store_url`
for the branch link where available. A missing day or holiday schedule
means unknown. Keep all special trading notes alongside the ordinary week.
Hours are local (Pacific/Auckland). Some notices omit the year or include
past dates. Don't infer which dates apply today or whether a store is open.
Quote the source link and UTC retrieval time. No page update date is given.

This site refuses some cloud servers. Run it from a home connection.
When `meta.skipped_count` is present, report the partial result and list
`meta.skipped` (names or card positions). Exit 2 indicates bad input or
a miss in a verified directory, 4 blocked access and 5 a network problem.
An empty or unverifiable directory or a miss with skipped cards exits 6.

## Terms

[Postie's terms](https://www.postie.co.nz/terms-and-conditions) allow
extracts for personal use, require attribution and reserve rights. Domestic
and private use only. Commercial reuse requires a licence. The MIT licence
covers the code. See [source notes](references/source-notes.md).
