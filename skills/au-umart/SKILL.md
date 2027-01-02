---
name: au-umart
description: "Look up Umart computer stores in Australia by branch, address, postcode or state. Fetch regular local opening hours, public holiday notices and renovation closures. No open-now verdict, stock or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Umart Online"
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
  thecolab.source_url: "https://www.umart.com.au/help/store-locations-opening-hours-928"
  thecolab.allowed_domains: "www.umart.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Umart Australia store directory

Use Python 3.10+ for a single public directory request. Some cloud
connections get HTTP 403. Run from a home connection if blocked.

```bash
python3 skills/au-umart/scripts/cli.py "Crows Nest" --json
python3 skills/au-umart/scripts/cli.py --state WA
python3 skills/au-umart/scripts/cli.py Glenorchy
```

- Omit filters for the directory. The positional query matches part of
  a branch name or listed address, including postcode. Combine with
  `--state` and an Australian state or territory abbreviation. Check the
  returned branch names. Some closed branches lack an address.
- Keep closure_notice, dated_closures and weekly hours together. Hours
  use local wall time with a zone for each branch. Queensland and WA have
  no daylight saving. The site gives no update date. Notices may be old
  and a reopening date may also appear at the end of a closure range.
  Never infer current opening, inclusive end dates or reopening from these.
- `--json` returns UTC retrieval time, directory_total, matching total and
  whether a separate holiday list was present. A missing list or empty set
  of notices leaves specific dates unconfirmed. There is no paging.
- Exit 2 means invalid input or no match. Blocked requests exit 4,
  network errors 5 and changed pages 6. Observe retry_after when supplied.

[Umart's terms, section 12](https://www.umart.com.au/help/terms-conditions-1076)
reserve rights and restrict reproduction, adaptation, display and
distribution of site material without authorisation. No open licence is
stated. Limit use to permitted factual lookups. See
[source notes](references/source-notes.md) for parsing boundaries.
