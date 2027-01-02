---
name: perth-farmer-jacks
description: "Look up Perth, Western Australia Farmer Jack's supermarkets by suburb for addresses, trading hours and published holiday exceptions. No live open status, specials or stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.place: "perth"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Farmer Jack's Supermarkets"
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
  thecolab.source_url: "https://www.farmerjacks.com.au/stores/"
  thecolab.allowed_domains: "www.farmerjacks.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Farmer Jack's Perth supermarkets

Use the [store directory](https://www.farmerjacks.com.au/stores/) to find
the suburb, then look up that store's hours. Use Python 3.10+ and the shared
lib/nzfetch.py. This site can time out from cloud servers. Run it from a
home connection if that happens.

```bash
python3 skills/perth-farmer-jacks/scripts/cli.py stores --json
python3 skills/perth-farmer-jacks/scripts/cli.py hours "North Beach" --json
python3 skills/perth-farmer-jacks/scripts/cli.py hours Ashby
```

Supply the exact suburb, ignoring case. Report all trading_hours lines in
order, including holiday exclusions. Store times are local Australia/Perth
(AWST, UTC+8 all year). The listing cannot confirm live opening, temporary
changes or any unlisted holiday hours. No phone lookups, catalogue or prices.

Each request reads one page. JSON includes results, publisher, source URL,
UTC retrieval time, total, returned and paging_complete. The latest_data
timestamp means page modification. The site gives no effective dates for
regular hours. This skill rejects pages last modified over 365 days ago as a
precaution. Errors exit 2 for invalid suburb or missing store, 4 for blocks
or rate limits, 5 for network failure and 6 for unverifiable data.

Farmer Jack's Supermarkets displays a copyright notice. Its linked
[privacy policy](https://www.farmerjacks.com.au/privacy-policy/) covers
personal information. No open licence or commercial reuse grant was found.
See [source notes](references/source-notes.md).
