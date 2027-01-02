---
name: nz-waitomo-caves
description: "Check New Zealand Discover Waitomo tour prices, child and family fare rules, duration, check-in and departure information for Waitomo Glowworm Caves, Ruakuri, Aranui, Black Labyrinth or Black Abyss. No combos, photography tour, bookings or live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "waitomo"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Discover Waitomo"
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
  thecolab.source_url: "https://www.waitomo.com/glowworms-and-caves/waitomo-glowworm-caves"
  thecolab.allowed_domains: "www.waitomo.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Discover Waitomo tours

Run in the skill directory. No authentication required.

```bash
python3 scripts/cli.py glowworm
python3 scripts/cli.py labyrinth --json
```

Choose `glowworm`, `ruakuri`, `aranui`, `labyrinth` or `abyss`.
Full tour names and the short names Black Labyrinth and Black Abyss also
work. The lookup returns each readable entry in that tour's single Prices panel, including exact family and
extra-child labels. Currency is NZD including GST. Keep the card fee with
the prices. Include any skipped fare labels from `meta.skipped` and their
count from `meta.skipped_count`. Read `meta.fare_terms` for the specific
tour's age and family rules, including under-four bookings or rafting
weight restrictions where stated. If only general terms are present,
`fare_terms` is null. Include the warning from `meta.notice`. For Black
Labyrinth, preserve both the general weight rule and the youth fare rule.
These excerpts cannot establish individual eligibility.
Combo and private tours, photography, booking inventory and
full safety requirements are outside scope.

Keep the check-in and departure locations together, especially for Aranui.
Times are local to Pacific/Auckland. Opening hours alone cannot confirm
a departure. Ruakuri's navigation has shown 1.5 hours while the actual
tour page says to allow 2 hours. The lookup uses the tour page.
`latest_data` is the published validity start, with `valid_until` inclusive.
Page update time is unknown. Retrieval time is UTC.

[Discover Waitomo terms](https://www.waitomo.com/terms-and-conditions)
state that prices and times may change without notice and tours depend on
availability and weather. No open licence or commercial reuse grant found.
[robots.txt](https://www.waitomo.com/robots.txt) signals search=yes,
ai-train=no and use=reference, and bars /api/ and named bots including GPTBot. Check that your use
is permitted. MIT applies to the code. See [source notes](references/source-notes.md).
