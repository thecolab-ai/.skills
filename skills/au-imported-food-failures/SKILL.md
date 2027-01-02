---
name: au-imported-food-failures
description: "Search Australia’s monthly DAFF imported food failure reports by food, origin, producer, test or holding order reference. Returns dates, reported results with units and criteria. No domestic recalls, label-only failures, clearance or safety advice."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Department of Agriculture, Fisheries and Forestry"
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
  thecolab.source_url: "https://www.agriculture.gov.au/biosecurity-trade/import/goods/food/inspection-testing/failing-food-reports"
  thecolab.allowed_domains: "www.agriculture.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian imported food failures

Search the [DAFF monthly reports](https://www.agriculture.gov.au/biosecurity-trade/import/goods/food/inspection-testing/failing-food-reports)
for imports that failed under the Imported Food Inspection Scheme.
These reports exclude label-only failures. They cannot establish recalls,
clearance, present safety or whether a particular retail item was affected.

```bash
python3 skills/au-imported-food-failures/scripts/cli.py --json
python3 skills/au-imported-food-failures/scripts/cli.py --search "French beans"
python3 skills/au-imported-food-failures/scripts/cli.py --month 2026-09 --search Salmonella --json
```

- Defaults to the latest linked report, which may lag by several months.
  Supply `--month YYYY-MM` for a linked report from January 2024 onwards.
  Example searches may age out or have no match. `--search` matches a
  case-insensitive substring including ISO dates. A complete D/M/YYYY date
  matches the exact failure day. Use `--search "HO 19361"` for a numbered
  HO reference across both new orders and matches. The category retains
  DAFF’s wording. A bare numeric category does not confirm an order.
- Each result is one test row. Repeated foods may have several tests.
  Include the date, product, origin, producer, reason, result with its
  original units, criteria and category. Null means missing. Preserve
  literal `n/a`. Keep “HO number” (new holding order) separate from
  “HO match” (existing order). Neither establishes current order status.
- JSON `meta.latest_data` is the report month and `report_updated` the
  page date. Quote both with the URL and UTC retrieval time. Dates are
  calendar labels. If `prior_month` is true, the printed failure predates
  the report month. Give both dates. `total` counts all test rows in this report before
  filtering and `returned` counts verified matches. If `partial`, name
  the skipped rows and reasons. They could affect the search. No paging.

Credit [Department of Agriculture, Fisheries and Forestry](https://www.agriculture.gov.au/about/copyright).
CC BY 4.0 unless otherwise stated. The Commonwealth Coat of Arms,
department logo and third-party or separately licensed material are
excluded. Results expand merged cells, reformat dates and filter rows.
See [source notes](references/source-notes.md).

A report without verifiable test rows exits 6. Safety and compliance remain unknown.
