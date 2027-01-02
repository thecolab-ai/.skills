---
name: au-remote-stores
description: "Check which Australian remote community stores appear in the National Indigenous Australians Agency’s dated Low-cost Essentials Subsidy Scheme list. Filter by state, community, store or operator. No current enrolment guarantee, prices, hours or stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "National Indigenous Australians Agency"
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
  thecolab.source_url: "https://www.niaa.gov.au/our-work/health-and-wellbeing/food-security-remote-first-nations-communities/low-cost-essentials-subsidy-scheme"
  thecolab.allowed_domains: "www.niaa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Remote stores in the Low-cost Essentials Subsidy Scheme

Read the dated [NIAA participating store tables](https://www.niaa.gov.au/our-work/health-and-wellbeing/food-security-remote-first-nations-communities/low-cost-essentials-subsidy-scheme)
using Python 3.10+ with Australia/Sydney time zone data and lib/nzfetch.py.
The tables cover enrolment in the National Code of Practice for Remote
Store Operations and the subsidy scheme.

```bash
python3 skills/au-remote-stores/scripts/cli.py --match Maningrida --json
python3 skills/au-remote-stores/scripts/cli.py --state QLD --match "Palm Island"
```

Omit both filters to list all rows. Use NT, QLD, WA or SA with --state.
The --match filter searches store name, community and manager for a
case-insensitive substring. Keep every matching row for a community.

Always say **as of** the list date (meta.latest_data) and include the
warning. The list can be months old. A match cannot confirm present
participation. Absence does not establish ineligibility. Stores choose
which items they stock. No prices or availability are returned.

JSON includes the source URL, UTC retrieval time, total before local filters,
returned count and paging_complete. All four tables appear on one page.
Exit 2 means invalid input or no match, 3 missing time zone, 4 blocked,
5 upstream failure and 6 changed, stale or incomplete data.
See [source notes](references/source-notes.md).

© Commonwealth of Australia 2020. National Indigenous Australians Agency.
Tables selected and reformatted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[NIAA terms](https://www.niaa.gov.au/copyright-disclaimer) exclude the
Commonwealth Coat of Arms, agency logo and third-party material.
