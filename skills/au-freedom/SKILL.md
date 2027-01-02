---
name: au-freedom
description: "Find Freedom furniture store addresses, public branch emails and phone numbers in Australia by suburb, postcode, state or service link. Check Click + Collect labels, kitchens and decorating links. No trading hours or stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Freedom"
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
  thecolab.source_url: "https://www.freedom.com.au/store-finder/country/AU"
  thecolab.allowed_domains: "www.freedom.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Freedom Australia store directory

For an individual personal shopping enquiry, supply a branch name,
address fragment or postcode. Optionally add --state (full name or
abbreviation) and --service ("Click + Collect" is a synonym for collect).
Leave at least five seconds between requests. One directory page,
no pagination.

```bash
python3 skills/au-freedom/scripts/cli.py Fyshwick --service collect-badge
python3 skills/au-freedom/scripts/cli.py --state NSW --service kitchens --json
python3 skills/au-freedom/scripts/cli.py 2640
```

Read decorator, kitchens and collect as links in the Services panel.
Use collect-badge to match the separate Click + Collect label under a
store name. Preserve restrictions including any branch-local pickup
times. Report the two indicators separately. Either can appear alone.
A null means unlisted. Neither indicates actual service availability.
[Collection conditions](https://www.freedom.com.au/click-and-collect-on-homewares-customer-care)
depend on the item and location.

JSON gives branch name, address, postcode, state, public store phone and email,
badge and distinct service link types. Meta gives the source URL, UTC
retrieval time, matched count and directory total. No source update date.
Report any `meta.skipped_count` and branch names in `meta.skipped` as gaps.
Trading hours are excluded because some public rows label 24 December
as Christmas Day. No inventory or warehouse search.

A zero national store count is unverified and exits 6. Exit 2 for invalid input or no match in a populated directory, 4 blocked, 5 network failure,
6 changed directory, unreadable list or no verified match with skipped branches.

[Website terms](https://www.freedom.com.au/terms-and-conditions) allow
personal use and legitimate purchasing enquiries, prohibit commercial
use and restrict copying to printing an individual page for personal
use. Do not store, republish or redistribute the directory.
See [source notes](references/source-notes.md).

Freedom’s robots.txt excludes /search/ and asks for five seconds between requests to the directory.
