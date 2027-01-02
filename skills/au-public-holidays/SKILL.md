---
name: au-public-holidays
description: "Look up Australian public holiday dates by state, territory or day in the Fair Work Ombudsman annual guides. Includes listed part days, substitute dates and regional qualifiers. Coverage excludes some local holidays and pay entitlements."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Fair Work Ombudsman"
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
  thecolab.source_url: "https://www.fairwork.gov.au/employment-conditions/public-holidays"
  thecolab.allowed_domains: "www.fairwork.gov.au,creativecommons.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian public holidays

Read one Fair Work Ombudsman annual guide. Choose 2026 or 2027, then optionally
filter by jurisdiction (ACT, NSW, NT, QLD, SA, TAS, VIC or WA) and local date.

```bash
python3 scripts/cli.py 2026 --state QLD
python3 scripts/cli.py 2027 --state VIC
python3 scripts/cli.py 2027 --date 2027-04-26 --json
```

Quote the entry with any regional, hours or occupation qualifier and footnote.
The guide includes capital city and selected regional dates. A missing entry
leaves local holiday status unknown. For a full local list use the jurisdiction
links on the annual page. This lookup cannot determine pay or leave entitlements.

Times are wall times in the place observing the holiday, with local daylight
saving where applicable. Queensland, WA and NT stay on standard time.
A pending date has a null `date` and the original `when`. Check
`meta.unconfirmed` even with a date filter. `guide_total` counts all published
entries across jurisdictions, `returned` counts matches and `paging_complete`
refers only to the single guide. `latest_data` is the page's content update date.

## Reuse

© Fair Work Ombudsman www.fairwork.gov.au. [2026 public holidays](https://www.fairwork.gov.au/employment-conditions/public-holidays/2026-public-holidays)
and [2027 public holidays](https://www.fairwork.gov.au/employment-conditions/public-holidays/2027-public-holidays)
are extracted, reformatted and filtered. The [copyright statement](https://www.fairwork.gov.au/website-information/copyright)
licenses covered material under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/legalcode)
for non-commercial use only. Preserve title, URL, attribution, licence link and
change notice. Exclusions include logos, trade marks, site design and third-party material.
No endorsement is implied.

See [source notes](references/source-notes.md) for parsing and test coverage.
