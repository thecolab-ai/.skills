---
name: au-mister-minit
description: "Find Mister Minit shops and mobile services in Australia and New Zealand. Check listed shoe repair, key cutting or engraving categories, regular hours and branch details. No holiday hours, quotes or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz,au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Minit Australia Pty Ltd"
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
  thecolab.source_url: "https://misterminit.co/pages/find-a-store"
  thecolab.allowed_domains: "misterminit.co"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mister Minit repair shops and mobile services

Find a branch by part of its shopping centre or suburb name, then read the individual page using its handle.

```bash
python3 scripts/cli.py find "Brisbane City"
python3 scripts/cli.py branch post-office-square-brisbane-city
python3 scripts/cli.py branch north-city --json
python3 scripts/cli.py branch mobile-services-sylvia-park --json
```

- `find` matches page handles ignoring case, with spaces treated as hyphens. It searches one international page sitemap. Counts include older pages, non-store links and other countries. Results are unverified candidates. Missing results do not rule out a branch. Try the [locator](https://misterminit.co/pages/find-a-store) for geographical searches.
- `branch` requires a matching AU or NZ branch record. Quote the listed name, country, contact and address. A mobile service can have no street address. Categories are published labels. They cannot establish that a specific job is available.
- Times use the branch's local clock in 24-hour format. Unknown days are null. Never assume a missing day means closed. Holiday exceptions, current opening and the schedule update date are unknown. No pricing, booking or call actions.
- `page_modified` and branch `latest_data` are sitemap modification dates with source offsets. They may reflect unrelated edits. Retrieval is UTC. Coverage is partial even when sitemap paging is complete.

The [terms of service](https://misterminit.co/policies/terms-of-service) cover browsing and sales under New South Wales law. No open licence or commercial reuse grant identified. See [source notes](references/source-notes.md).
