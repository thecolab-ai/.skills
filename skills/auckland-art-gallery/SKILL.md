---
name: auckland-art-gallery
description: "Look up current exhibitions and upcoming events at Auckland Art Gallery Toi o Tāmaki in New Zealand. Search by title or category and see date spans, Free, Sold out and other admission labels. No session availability, daily schedule or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Tātaki Auckland Unlimited"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.aucklandartgallery.com/visit/events"
  thecolab.allowed_domains: "www.aucklandartgallery.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Art Gallery Toi o Tāmaki

Run from the skill folder. Choose the [upcoming events](https://www.aucklandartgallery.com/visit/events)
or [current exhibitions](https://www.aucklandartgallery.com/visit/exhibitions)
section. Use a word or phrase from a title or category, ignoring case and
macrons. Omit the query to see all cards in that section.

```bash
python3 scripts/cli.py events --json
python3 scripts/cli.py events Waitangi --free
python3 scripts/cli.py exhibitions --json
```

- `--free` selects only the exact admission label Free. Keep other labels
  as published, including any membership, pricing or sold-out wording.
  Dollar amounts refer to NZD. The listing cannot confirm ticket inventory.
- Report the gallery's local dates (Pacific/Auckland), admission text and
  detail URL. A range can describe recurring sessions. Never infer daily
  availability, opening hours or a particular session from those dates.
- `meta.total` counts matches after local filtering and `listed` counts the
  full section. The CLI checks all pages first. Preserve `meta.warnings`.
  Publication dates are unknown (`latest_data` is null). Retrieval is UTC.
  See [source notes](references/source-notes.md).

© Tātaki Auckland Unlimited. The [gallery terms](https://www.aucklandartgallery.com/terms-of-use)
incorporate [Tātaki Auckland Unlimited's terms](https://aucklandunlimited.com/terms-conditions).
Commercial exploitation is prohibited. Personal non-commercial or internal
business use is permitted. Reproduction for information must be accurate,
acknowledge the source and copyright, and avoid misleading or derogatory
context. Separate permission is required for marks. Attribute the gallery
and Tātaki Auckland Unlimited when quoting listings. MIT covers the code.
