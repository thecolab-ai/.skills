---
name: au-business-counts
description: "Australian business counts, entries, exits, change and rates by state or national industry division in the latest ABS financial years. Covers actively trading businesses, excludes individual ABN searches and insolvency statistics."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Bureau of Statistics"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.abs.gov.au/statistics/economy/business-indicators/counts-australian-businesses-including-entries-and-exits/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian business counts, entries and exits

Use the latest ABS Counts of Australian Businesses workbook. Choose a
financial year ending in June, defaulting to the last year in the file.

```bash
python3 scripts/cli.py state --match WA
python3 scripts/cli.py industry --match "Health care" --json
python3 scripts/cli.py state --year 2022-23 --match NSW --json
python3 scripts/cli.py industry --match Unknown
```

- Omit `--match` for the whole table, including its national total. Match
  name fragments ignoring case. State codes and full state names match
  exactly. Use AU for Australia, OTHER for Other Territories/Currently
  Unknown, or All Industries for the national industry total.
- State and industry are separate breakdowns. Each multi-location business
  counts in a single geography. State changes include net movement of
  surviving businesses. Entries include more than births and exits include
  more than cancellations. Do not equate exits with insolvencies.
- Quote the selected year (`meta.year`), counts of active businesses,
  published percentage rates, workbook release date, source and UTC
  retrieval time. JSON rates are decimal strings or null for unpublished
  rates. The workbook can revise earlier counts. Flag `possibly_stale`
  and keep historical years distinct from `latest_data`.
  See [source notes](references/source-notes.md).

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. Output normalises names and numbers.
