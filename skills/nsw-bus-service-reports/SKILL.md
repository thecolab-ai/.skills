---
name: nsw-bus-service-reports
description: "Look up monthly bus cancellations, untracked trips, complaints per 100,000 boardings and driver vacancies by NSW reporting region in Australia. Excludes individual contract, route, operator and live bus information."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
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
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/dataset/greater-sydney-outer-metropolitan-bus-service-performance-data"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW bus service reports

Read the monthly [Transport for NSW Bus Performance Reports](https://opendata.transport.nsw.gov.au/data/dataset/greater-sydney-outer-metropolitan-bus-service-performance-data) from this folder.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --region ROM --month 2023-07 --json
python3 scripts/cli.py --region GS --all --json
```

- The publisher covers Greater Sydney and outer metropolitan bus contracts. Quote the workbook region codes `GS` and `ROM` exactly. No operator, route, punctuality or real-time lookup. The catalogue does not provide a geographic boundary for either code.
- Use the latest month marked by the publisher, `--month YYYY-MM` for one period or `--all` for the series. Omit the region for both. Report the month in Australia/Sydney, resource date, workbook link and UTC retrieval time. Keep any stale warning. Empty trailing placeholders are excluded. An unavailable month exits 2.
- Cancellations and untracked trips are percentages of timetabled services measured at the first transit stop. Untracked does not imply cancelled. Do not combine the two. Complaint rates are per 100,000 boardings. Driver vacancies are counts.
- `total` counts all reported region-months before filtering. The unpaginated workbook is checked in full. An inconsistent release, partial row or missing month exits 6.

Credit Transport for NSW. The [open data licence](https://opendata.transport.nsw.gov.au/datalicence) is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI and trimmed fixture select and reformat spreadsheet values.

See [source notes](references/source-notes.md), `scripts/provenance.py`, `scripts/test_contract.py` and `scripts/smoke_test.py`.
