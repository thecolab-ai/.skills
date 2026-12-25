---
name: au-naloxone-sites
description: "Find Australian Take Home Naloxone program sites by postcode or suburb and state. Returns participating service names and addresses from the department locator. Cannot confirm supply, hours or availability, or give medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Australian Government Department of Health, Disability and Ageing"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/Take_Home_Naloxone_Program/FeatureServer/0"
  thecolab.allowed_domains: "services5.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Take Home Naloxone sites

Find registrations in the Department's [participating site locator](https://www.health.gov.au/our-work/take-home-naloxone-program/where-to-access-naloxone).
A registration does not establish stock or opening hours. The Department
notes that providers may have limited stock. Keep this caveat with the results.

Run from this skill directory.

```bash
python3 scripts/cli.py --postcode 0800
python3 scripts/cli.py --locality Richmond --state VIC --json
```

Choose one four-digit postcode (keep leading zeros) or exact suburb or town
name, ignoring case. Either accepts an optional state or territory abbreviation.
Omit the state to include namesakes across Australia. Filtering happens locally.
This is a directory lookup without distance ranking, stock checks or medical advice.

Report the organisation and address as listed. The same site can appear
more than once. Record IDs identify rows within the current extract only.
The JSON `meta` contains the layer URL, UTC retrieval time, data edit time
(`latest_data`), national count, match count, paging and skipped records.
An edit time says nothing about when an individual site last confirmed details.
Report any staleness warning and partial coverage. A missing match leaves
availability unknown. Exit 2 means invalid input or no match in a populated
directory, 4 blocked, 5 unavailable and 6 unverifiable data. A verified empty
directory exits 0 with no results.

Adapted from the Australian Government Department of Health, Disability and
Ageing [Take Home Naloxone Program data](https://www.arcgis.com/home/item.html?id=c50545cc094c44e8b8b08ce985631260)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute the
Department and indicate changes. See `references/source-notes.md` for field and
paging checks. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
