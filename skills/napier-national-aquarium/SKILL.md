---
name: napier-national-aquarium
description: "Check National Aquarium of New Zealand admission prices in Napier, Hawke’s Bay resident discounts and proof requirements, opening hours, last entry, keeper feeding times, child supervision, parking and wheelchair access. No ticket sales or live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "hawkes-bay"
  thecolab.place: "napier"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "National Aquarium of New Zealand, Napier City Council"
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
  thecolab.source_url: "https://www.nationalaquarium.co.nz/visit/plan-your-visit/"
  thecolab.allowed_domains: "www.nationalaquarium.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# National Aquarium in Napier

Run from the skill folder. Each lookup reads [Plan Your Visit](https://www.nationalaquarium.co.nz/visit/plan-your-visit/) and [Hawke’s Bay Local Rates](https://www.nationalaquarium.co.nz/home/hawkes-bay-local-rates/).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py
```

- Report standard and HB Locals amounts in NZD with the printed age, ID and family conditions. Include the in-person restriction and proof requirements from `local_rates` when reporting discounts. Null means no separate local amount printed.
- Use Pacific/Auckland time. Keep the last entry time and Christmas closure alongside daily hours. Include every listed time for a requested feeding. Exclude paid encounters, temporary changes, availability and ticket purchases.
- Keep `child_supervision` separate from kids ticket ages. Give the printed limit with `parking`. Use `address`, `accessible_parking` and `wheelchair_access` for arrival questions.
- When `meta.partial` is true, report `skipped_count` and the names in `skipped`. Missing details are unknown.
- Quote both relevant links and UTC retrieval times. The pages do not date these rates or times. See [source notes](references/source-notes.md).

[robots.txt](https://www.nationalaquarium.co.nz/robots.txt) disallows automated access to this path for named crawlers. Check that your use is allowed. The aquarium footer and [Napier City Council copyright notice](https://www.napier.govt.nz/our-council/about-this-site/copyright-and-privacy) reserve Council and third-party rights. The Council grants browser and print viewing rights and requires express written permission for republication on other sites. No open licence is stated for these pages.
