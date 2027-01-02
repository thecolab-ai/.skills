---
name: nz-wonky-box
description: "Check New Zealand Wonky Box contents by island, box size and type for the date on the public page. Includes fruit, vegetable and farmer’s meat boxes. No orders, prices, personalised exclusions or guaranteed delivery contents."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Wonky Limited"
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
  thecolab.source_url: "https://www.wonkybox.nz/box-contents"
  thecolab.allowed_domains: "www.wonkybox.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wonky Box contents

Read one island's [public contents page](https://www.wonkybox.nz/box-contents).
Use for the published list only. A customer's delivery can differ through
substitutions or exclusions. Avoid inferring allergen safety, a delivery
date or item quantities from this list.

Run from the skill folder. No account is needed.

```bash
python3 scripts/cli.py north --size small --type mixed --json
python3 scripts/cli.py south --type fruit
python3 scripts/cli.py north --type meat
```

Choose `north` or `south`. Omit both filters to see every box on the page.

| Type | Supported sizes |
| --- | --- |
| `mixed` (fruit and veg), `veg` | `small`, `medium`, `large` |
| `meat` | `small`, `large` |
| `fruit` | `one` |

Keep the island, size, item names and any printed weights together. G means
grams. Quote the date label exactly as shown in `meta.latest_data` and give
the URL and UTC retrieval time. The heading gives no year. The skill checks
for a matching day up to 365 days back or four weeks ahead in Pacific/Auckland time. Include any
warning about older or upcoming contents and any skipped boxes in `meta.warning`. Never promise that a
particular order will contain these items.

[Wonky Limited’s terms](https://www.wonkybox.nz/terms-of-service-policies/terms-of-service)
require permission for commercial copying or reuse of site content. They
allow similar substitutions of equal or greater value when items are
unavailable. The fixture uses sample item names. See
[source notes](references/source-notes.md).
