---
name: nsw-park-fees
description: "New South Wales, Australia motor vehicle entry fees from the NSW National Parks fee list. Search park names, reserves or named precincts for published daily, hourly, seasonal and precinct charges and fees under review. No annual passes, camping fees, payment, closures or cost calculation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "NSW National Parks and Wildlife Service"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nationalparks.nsw.gov.au/passes-and-fees/fee-collecting-parks"
  thecolab.allowed_domains: "www.nationalparks.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW park entry fees

Read [the NSW fee list](https://www.nationalparks.nsw.gov.au/passes-and-fees/fee-collecting-parks)
from this directory. Omit the filter to list all published entries or
use part of a park or reserve name, ignoring case. When no name matches,
`--park` searches the fee lines, including precincts and review status.
`meta.notice` identifies fee text matches. Keep the whole park listing.

```bash
python3 scripts/cli.py --park Kosciuszko
python3 scripts/cli.py --park "Chowder Bay" --json
python3 scripts/cli.py --park "Sydney Harbour" --json
```

Return all fee lines for each matching park, the park links, source URL
and UTC retrieval time. The page has no publication date. **Freshness is
unknown.** The list includes entries with collection under review. A
missing name means unknown. Never infer free entry from an absent listing.

- `meta.entry_basis` gives the published rule for vehicles, pedestrians and
  cyclists when present. Only quote a vehicle-specific price where stated.
- A partial result names and counts skipped parks in `meta.notice`. Totals
  count verified parks. A miss with damaged listings exits 6.
- Prices are in AUD for motor vehicle entry. Retain
  all seasons, precincts, caps, local NSW hours and exceptions. No totals,
  annual pass comparison, camping costs or payment.
- Entry fees say nothing about access. Use nsw-park-alerts for notices.

## Terms

[Site terms](https://www.nationalparks.nsw.gov.au/terms-of-use) limit
use to personal, non-commercial purposes. © State of New South Wales
(DCCEEW). The [copyright statement](https://www.nationalparks.nsw.gov.au/copyright-disclaimer)
licenses department content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
with exceptions including trademarks and third-party material. Keep the
credit and identify extracts as filtered and reformatted. See
[source notes](references/source-notes.md).
