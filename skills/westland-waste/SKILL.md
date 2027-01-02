---
name: westland-waste
description: "Read Westland District waste site addresses, regular and seasonal hours, council acceptance notes, disposal fees and bin charges on New Zealand’s West Coast. Excludes holiday hours, live status and fee calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "west-coast"
  thecolab.place: "westland"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Westland District Council"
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
  thecolab.source_url: "https://www.westlanddc.govt.nz/waste-and-recycling/transfer-stations/"
  thecolab.allowed_domains: "www.westlanddc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Westland Waste

Read Westland District Council's [regular site hours](https://www.westlanddc.govt.nz/waste-and-recycling/transfer-stations/)
or [waste management fees](https://www.westlanddc.govt.nz/your-council/plans-policies-and-bylaws/fees-and-charges/)
from this directory. Both commands take `--json`.

```bash
python3 scripts/cli.py hours --site Franz
python3 scripts/cli.py fees --json
```

- Omit `--site` to see all locations. It matches part of a name ignoring
  case. Keep seasonal labels, addresses and temporary site qualifiers.
  Times are local to Pacific/Auckland. The hours page is undated. It refers
  holiday hours to a social page, returned as a link only. Never report
  live opening status. Acceptance notes describe council groups. Individual
  facilities may differ, particularly Fox Glacier mobile recycling and
  Haast Landfill.
- Fees are NZD. Preserve the effective period, GST, load and levy wording,
  site group, unit, asterisks and trailer footnote. These are published
  prices only. No fee calculations or legal interpretation. Do not assign
  sites to the non-weighbridge table or guess prices at omitted thresholds.
- Include the council link and UTC retrieval time. Totals count sites or
  charge rows in the selected council section.

[Council copyright](https://www.westlanddc.govt.nz/copyright-and-disclaimer/)
limits reuse to personal, informational and non-commercial purposes unless
written permission is obtained. Acknowledge the source and copyright,
preserve accuracy and exclude logos and third-party material. See
[terms](https://www.westlanddc.govt.nz/terms-of-use/) and
[source notes](references/source-notes.md).

Facebook robots.txt excludes all crawlers. Do not fetch Facebook links from the council page.
