---
name: nz-weekly-travel
description: "Look up Stats NZ provisional weekly international arrivals for overseas visitors or returning New Zealand residents by country, NZ port, duration and travel purpose. Counts rounded to the nearest 10. Excludes migration, departures and daily totals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Stats NZ"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.stats.govt.nz/indicators/international-travel-provisional/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Weekly international arrivals in New Zealand

Look up provisional counts from [Stats NZ international travel](https://www.stats.govt.nz/indicators/international-travel-provisional/).
Run in the skill directory. Each call waits ten seconds between the page
and ZIP under [robots.txt](https://www.stats.govt.nz/robots.txt).
Space calls at least ten seconds apart too.

~~~bash
python3 scripts/cli.py visitors --country Australia --port "Auckland airport" --purpose "Holiday/vacation" --json
python3 scripts/cli.py residents --country Fiji
~~~

- Choose visitors (overseas visitors) or residents (returning NZ residents).
  Use --week YYYY-MM-DD for a Sunday ending on the NZ calendar. Omit for
  the latest CSV week. It can lag the page update by several weeks.
- For visitors, --country means country or region of residence and
  --duration means length of stay. For residents they mean main country
  visited and length of absence. Length of stay is subject to revision.
  Use --port for the NZ arrival port and --purpose for the travel purpose.
  Use exact CSV labels ignoring case, such as "01-03 days" or "Business".
  Unknown labels give the available choices for that week.
- Omitted filters use published Total cells. Never add overlapping
  countries, regions and totals. Report **provisional arrivals rounded
  to the nearest 10**. Totals can differ from sums. An absent combination
  has unknown count. These figures cannot establish migration or departures.
- Cite Stats NZ, the ZIP link, week ended, all categories, page update
  date and UTC retrieval time. latest_data is the newest CSV week.
  The command reads the entire selected series and returns all matching rows with their original labels.
- Exit 2 covers invalid filters and missing combinations, 4 blocked or rate
  limited, 5 unavailable and 6 changed data. An overdue indicator triggers a warning.

[Stats NZ copyright](https://www.stats.govt.nz/about-us/copyright/) permits
reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless
otherwise specified. Attribute Stats NZ and identify changes. Photos,
graphics, logos and separately licensed content are excluded. Results and
trimmed fixtures adapt Stats NZ provisional international travel data.
See [source notes](references/source-notes.md).
