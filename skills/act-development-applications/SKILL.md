---
name: act-development-applications
description: "Check ACT development applications in Canberra, Australia by DA number, division (suburb), section or block. Returns ACTmapi active or completed records, lodgement dates, subclasses and published decisions. No permit advice or public comment deadlines."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Australian Capital Territory"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services1.arcgis.com/E5n4f1VY84i0xSjy/arcgis/rest/services/ACTGOV_ACTIVE_DEVELOPMENT_APPLICATIONS/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com,www.actmapi.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT development applications

Choose the active or completed ACTmapi layer. Search by DA number or an
exact division (suburb) name. Within a division, optionally narrow to a
section, then a block. All three are needed to identify a specific block.
Use digits for section and block. The DA number can include the DA
prefix. Division names accept curly quotes, optional apostrophes in
O’Connor and O’Malley, macrons and dashes in place of spaces.

```bash
python3 skills/act-development-applications/scripts/cli.py search active --division Dickson --json
python3 skills/act-development-applications/scripts/cli.py search completed --division Dickson --section 4 --block 84 --json
python3 skills/act-development-applications/scripts/cli.py search completed --da 202645758 --limit 2
```

- Report the layer and dates with the DA number, block, application type and
  subclass. Completed records also give the decision text, decision date and
  actual finish date where supplied. Keep these separate. Null means unknown.
  Dates are calendar dates in Canberra (AEST or AEDT). Keep the source
  block key and numeric activity and completed status codes verbatim.
  Use the decision text for the recorded outcome.
- One application can have rows for multiple blocks or subclasses.
  `total` and `returned` count rows. `distinct_das_on_page` counts DA numbers
  on this page only. Never sum this across pages. For a full count, collect
  distinct DA numbers across every page of the same search. If
  `skipped_count` is positive, name the skipped rows from `skip_reasons`
  and flag the count of distinct applications as incomplete.
- Results start at offset zero, newest lodgement first. `--limit` defaults to
  50 (1–200). Continue with `--offset` set to `next_offset` until
  `paging_complete` is true. Restart if `latest_data` (layer data edit in UTC)
  or the total changes. Quote retrieval time in UTC and the layer URL.
- A confirmed zero returns an empty list. Neither layer establishes that a block
  is free of applications. This lookup omits geometry, documents and
  notification periods.

[Active](https://www.arcgis.com/home/item.html?id=33606072acd849f1955581c1d9963fa4)
and [Completed](https://www.arcgis.com/home/item.html?id=e30dfeaadddf4442b8a99bc15da13d56)
Development Applications from ACTmapi © Australian Capital Territory,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Retain this credit,
the source and [data terms and disclaimer](https://www.actmapi.act.gov.au/terms-and-conditions).
Identify changes and avoid implying endorsement. ACT disclaims warranties
of accuracy, completeness or currency. Output and fixtures select fields
and format dates.

See [source notes](references/source-notes.md) for parsing details.
`scripts/provenance.py` formats results. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for a bounded live check.

ACTmapi’s robots.txt asks for 20 seconds between requests and excludes GPTBot on its website, while the separate ArcGIS service used here returned 403 for robots.txt.
