---
name: au-hanaromart
description: "Find Hanaromart Asian supermarket listings in Australia by suburb, centre, state or postcode, with local trading hours and uncertain days flagged. No holiday hours, open-now status or stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic,qld"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Hanaromart"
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
  thecolab.source_url: "https://www.hanaromartonline.com/hanaromart-shop"
  thecolab.allowed_domains: "www.hanaromartonline.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hanaromart Asian supermarket hours

Read the [Australian directory](https://www.hanaromartonline.com/hanaromart-shop) from this folder.

```sh
python3 scripts/cli.py 4870 --json
python3 scripts/cli.py Melbourne
python3 scripts/cli.py Sunnybank --json
```

Omit the query for all cards. Search names or addresses by substring, ignoring case, accents, quotes and dash styles. Mount also matches Mt. Enter QLD, NSW, VIC or the full state name to find cards with a verified state. Cards without a verified state are excluded from state searches. Four digits match only a published postcode. Some addresses are incomplete. Counts refer to cards on this one directory page.

Report partial results with the skipped count, card numbers and names where available. If only the directory heading appears, an unfiltered lookup reports no visible cards with coverage unknown. Never infer that there are no stores. A filtered search on that page, an unreadable directory or a search with only possible matches in skipped cards exits 6.

Give the store name, listed address, local trading hours, warnings, retrieval time (UTC) and directory link. The listing has no effective date. It cannot confirm holiday hours or whether a store is open now. Queensland uses AEST throughout the year. Victorian and NSW stores observe AEST and AEDT. A null zone means the state could not be verified from the address.

Keep day groups as published. Treat reversed ranges such as “Sun - Mon”, overlapping days and omitted days as unknown. Do not assume a store is closed on an omitted day. A Knox listing with an Oakleigh address has its address and postcode withheld. Use the directory as the source because some linked pages refer to different suburbs.

The directory footer has an unlinked terms label and a copyright notice. No public reuse licence or commercial permission was identified. See [source notes](references/source-notes.md).
