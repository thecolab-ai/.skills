---
name: nz-better-burger
description: "Find Better Burger NZ branches by suburb or address, with listed daily opening hours, airport access details and published phone numbers. No live open status, holiday confirmation, menu prices or ordering."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Better Burger"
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
  thecolab.source_url: "https://www.betterburger.co.nz/locations/"
  thecolab.allowed_domains: "www.betterburger.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Better Burger branches

From this directory, search any part of the displayed branch name or address.
Case, commas and macrons are optional. These are text matches. Check the
full address before reporting a city or airport terminal. “Wellington” can
match Mount Wellington Highway in Auckland.

~~~sh
python3 scripts/cli.py "airport" --json
python3 scripts/cli.py "Whangaparaoa"
python3 scripts/cli.py "Auckland CBD" --json
~~~

Return all matching cards and the number listed on the single directory page.
If `meta.partial` is true, give the skipped count and names. A query with
no verified match on a partial directory exits 6.
Quote opening hours as printed in Pacific/Auckland time. Preserve vague times
such as “late” and “8-8.30pm”. A null phone or service note means the card
omits it. Keep terminal and access details with the address.

Include the [Better Burger directory](https://www.betterburger.co.nz/locations/),
retrieval time and page modification date. Branch hours have no effective date.
Confirm special hours with the store before relying on them.

The directory footer states © 2024 Better Burger. All rights reserved.
No separate reuse terms found there. Check permission for commercial use or
redistribution. See [source notes](references/source-notes.md).
