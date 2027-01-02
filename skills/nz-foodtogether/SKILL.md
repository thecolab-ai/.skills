---
name: nz-foodtogether
description: "Find New Zealand Foodtogether fruit and vegetable co-op pickup hubs by suburb, region or postcode. Check box prices, order deadlines, usual pickup times, invitation restrictions and breaks. No membership, orders or confirmed collection dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Foodtogether Aotearoa"
  thecolab.source_type: "mixed"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://foodtogether.co.nz/"
  thecolab.allowed_domains: "foodtogether.co.nz,foodtogether-site.white-disk-c45b.workers.dev"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Foodtogether community produce hubs

Look up one place in the [Foodtogether hub finder](https://foodtogether.co.nz/#hubs).
Run from this skill directory. No account is needed.

```bash
python3 scripts/cli.py 0626 --json
python3 scripts/cli.py Ngaruawahia
python3 scripts/cli.py Gore --json
```

Search by hub name, suburb or market (a substring ignoring case and macrons)
or exact postcode, including leading zeroes. Many hubs have no postcode.
A market groups hubs and can differ from their town.

Report the site notice first, then the directory label, invitation
restriction and any break dates. Keep dates as printed, including missing
years. Give usual pickup and order deadlines in Pacific/Auckland time only
as a schedule. Neither the schedule nor a membership label confirms a
collection date or that ordering is open.

Box prices are NZD including GST. Quote the box names as listed. Null
fields are unknown. Use the public hub link, feed update and UTC retrieval
time. If `meta.stale` is true the feed is over 14 days old. Treat it as
historical and confirm directly with Foodtogether.

No public reuse licence or commercial permission was identified in the
[finder](https://foodtogether.co.nz/) or its
[privacy information](https://foodtogether.co.nz/#privacy). Check permission
before redistributing. The skill never joins a hub, orders, submits a form
or reads member details. See [source notes](references/source-notes.md).
