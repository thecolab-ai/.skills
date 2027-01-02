---
name: auckland-sky-tower
description: "Look up Sky Tower admission and annual pass prices and benefits, admission inclusions, family tickets, Sky Deck add-ons and seasonal opening and last entry times in Auckland, New Zealand. No booking, live opening status or combined attraction offers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "SkyCity Auckland"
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
  thecolab.source_url: "https://skycityauckland.co.nz/sky-tower/"
  thecolab.allowed_domains: "skycityauckland.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Sky Tower

From this directory, read [SkyCity Auckland’s Sky Tower page](https://skycityauckland.co.nz/sky-tower/).

```bash
python3 scripts/cli.py --json
```

Omit `--json` for text. Report direct ticket prices in NZD, keeping age bands and family composition. The listed child bands skip age two. Report that price as unknown. Keep Sky Deck supplements in individual / family order. Separate annual passes from admission tickets and retain the child supervision and SkyBar restrictions.

Read `admission_options` for standard entry and the upgrade, and `annual_pass_benefits` for discounts and exclusions. Retain the SkyBar age and ID conditions even where the options use softer wording. Report any conflicting heights in the warning. Check `meta.skipped_count` and `meta.skipped` for unverifiable prices or times.

If the whole options block is absent, the warning flags unavailable inclusions and benefits. Use the verified prices, hours and ticket conditions only.

Use the whole seasonal schedule in Pacific/Auckland time. Keep last entry separate from closing time. Include the closure warning. No live status, date-specific opening guarantees, ticket availability, bookings or package quotes.

Quote the source URL, UTC retrieval time, warning and `latest_data` from the [sitemap](https://skycityauckland.co.nz/sitemap.xml). That date records a page edit. Price effective dates and the schedule year are unknown.

© SkyCity Auckland. All rights reserved. The [legal disclaimer](https://skycityauckland.co.nz/legal-disclaimer/) disclaims accuracy and suitability. No open licence or commercial reuse grant found. Check permission for republication. The site may refuse cloud servers. Use a home connection if blocked.

Read [source notes](references/source-notes.md) for parsing and errors. JSON uses `scripts/provenance.py`. Check with `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
