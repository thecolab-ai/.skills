---
name: nz-plumbing-world
description: "Find Plumbing World branches across New Zealand by name or region and read a branch address, phone, regular opening hours and separate trade or winter hours when listed. No stock, holiday schedule or live open status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Plumbing World"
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
  thecolab.source_url: "https://www.plumbingworld.co.nz/stores"
  thecolab.allowed_domains: "www.plumbingworld.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Plumbing World branches

Read the [NZ branch directory](https://www.plumbingworld.co.nz/stores)
from this directory.

```sh
python3 scripts/cli.py --find northland
python3 scripts/cli.py --branch bream-bay --json
python3 scripts/cli.py --branch dunedin
```

- No arguments lists all branches. Search matches part of a region
  or branch name ignoring case, macrons, quotes and dash styles.
  “Bay of Plenty” and “Central Plateau” each return the whole combined
  BOP/CENT PLATEAU directory group, which includes other areas.
  Pass the returned slug or exact label to `--branch` for one branch.
  Branch details include latitude and longitude when both are published.
  Totals cover the one unpaged directory. Report `partial`, `skipped_count`
  and `skipped`. A miss with unreadable entries exits 6.
- Keep the full branch label. Some listings are trade branches.
  Preserve separate trade or winter hours and any exceptions as published.
  Null means no separate schedule listed. No stock or bookings.
- Cite source URL and UTC retrieval time. The directory is undated.
  These are regular Pacific/Auckland hours. No live opening or holiday
  confirmation. Check the [home page](https://www.plumbingworld.co.nz/)
  for seasonal notices.
- Bad input or no match exits 2, blocked access 4, network failure 5
  and unverified source data 6. Some cloud requests receive HTTP 404.
  Try a New Zealand home connection.

## Terms

[Plumbing World conditions](https://www.plumbingworld.co.nz/terms-and-conditions)
limit access to personal use, permit personal printing unless prohibited
and require written permission for resale. No commercial reuse grant
identified. For GPTBot and specified Meta agents robots.txt disallows
automated access to this path. Check that your use is allowed.
MIT covers the code. See [source notes](references/source-notes.md).
