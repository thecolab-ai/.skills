---
name: hastings-parking-fees
description: "Find Hastings District Council parking fees in Hawke’s Bay, New Zealand. Look up on-street and off-street prices, permits, infringement code amounts including each overstay band, and towing charges by weight and time. No ticket decisions, payment or disputes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "hawkes-bay"
  thecolab.place: "hastings"
  thecolab.category: "transport"
  thecolab.source_owner: "Hastings District Council"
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
  thecolab.source_url: "https://www.hastingsdc.govt.nz/services/parking/fees-and-costs/"
  thecolab.allowed_domains: "www.hastingsdc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hastings parking fees

Look up [Hastings District Council’s parking schedule](https://www.hastingsdc.govt.nz/services/parking/fees-and-costs/)
from this folder. Allow at least five seconds between calls as requested in
[robots.txt](https://www.hastingsdc.govt.nz/robots.txt).

```bash
python3 scripts/cli.py --section parking
python3 scripts/cli.py --code P106 --json
```

Omit the filter for the full single-page table, choose `parking`,
`infringements` or `towage` with `--section`, or supply one code.
Paired quotes, spaces and a single dash between the letter and three
consecutive digits are accepted. For example, “P–106” matches P106.
Both text and JSON preserve each published row.

- Cite the source URL, UTC retrieval time, approval dates, NZD amounts,
  GST note and charging units. Times are local to Hastings (Pacific/Auckland).
  If `outside_period`, current charges are unknown.
- Keep all bands for a code and quote the council’s boundaries. Leave gaps
  unresolved. Some offences are unlisted. Never determine liability, choose
  a band for a ticket or calculate a charge.
- For towage include the weight and both time conditions. Give returned and
  total counts and carry any skipped labels forward when `partial` is true.

© Hastings District Council. The [copyright and privacy notice](https://www.hastingsdc.govt.nz/our-council/about-this-site/copyright-and-privacy/)
limits reproduction to viewing in a browser or on a printout and reserves
other rights. No open or commercial licence identified. Reproduction,
framing or reformatting on another site requires written permission.
Link to the original. See [source notes](references/source-notes.md).
