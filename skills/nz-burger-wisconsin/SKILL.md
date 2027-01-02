---
name: nz-burger-wisconsin
description: "Look up Burger Wisconsin New Zealand branch addresses, phone numbers, hours and closure notes by suburb, branch or area. Includes split shifts. The undated directory cannot confirm holiday dates, live opening, menu prices or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Burger Wisconsin"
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
  thecolab.source_url: "https://www.burgerwisconsin.co.nz/locations"
  thecolab.allowed_domains: "www.burgerwisconsin.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Burger Wisconsin NZ locations

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py Wairau --json
python3 scripts/cli.py Rolleston
python3 scripts/cli.py Wadestown
python3 scripts/cli.py "Hawke's Bay" --json
```

Search part of a branch name, address or area heading. Matching ignores
case, accents, quotes and dash styles. Mount and Road match Mt and Rd
with or without a full stop. No match in a populated directory is an error.
Add `--json` for structured output. `listed` counts all branches on the
page and `total` counts verified matches. If `partial` is true,
report the `skipped` count and `skipped_branches` names. An unreadable
card may hide a match.

Keep the `hours_text` lines together in order, including any closure
notes and split shifts. The directory is undated. Times are local to
New Zealand (Pacific/Auckland). Retrieval is UTC. Holiday notes may
omit the year or contain unusual dates. Do not silently correct them
or infer missing hours. Confirm specific dates with the branch.

Credit and link to [Burger Wisconsin](https://www.burgerwisconsin.co.nz/locations).
The linked [privacy and refund policy](https://www.burgerwisconsin.co.nz/privacy-and-refund-policy)
covers visitor data and orders. No separate directory reuse licence was
identified. MIT covers the code. See [source notes](references/source-notes.md).
