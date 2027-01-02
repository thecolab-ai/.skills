---
name: au-reproductive-health-clinics
description: "Find Australian perinatal mental health centres and endometriosis and pelvic pain clinics by state, suburb or name. Gives the Department's published operating or planned status and listed addresses. No appointments, availability checks or medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/Perinatal_Mental_Health_Centres/FeatureServer/0"
  thecolab.allowed_domains: "services5.arcgis.com,www.arcgis.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian perinatal mental health and pelvic pain clinics

Search one of the Department's maps from this directory.

```bash
python3 scripts/cli.py perinatal --state VIC
python3 scripts/cli.py pelvic --find Cairns --json
```

Choose `perinatal` for [perinatal mental health centres](https://www.health.gov.au/perinatal-mental-health-centres)
or `pelvic` for [endometriosis and pelvic pain clinics](https://www.health.gov.au/our-work/endometriosis-and-pelvic-pain-clinics).
Omit filters for the national list. Combine a state or territory abbreviation
with a substring in the name, locality, address, perinatal partner or pelvic
clinic postcode. Search ignores case, accents, apostrophes and differences
in spacing or dashes. For pelvic clinics, a full Primary Health Network (PHN)
name or code also matches. Check the locality before describing a PHN match.
Give the listed partner or clinic website if relevant. Links are unvisited.

Quote `published_status` and the directory month together. A site with an address
can still be under establishment. Keep planned year ranges as printed. TBC means
unconfirmed. Locality and address can differ. The source may have spelling and
postcode errors. Neither program covers every provider. Appointment availability,
hours and referral requirements are unknown. No medical advice or booking.

JSON `meta` reports the source, UTC retrieval time, listing count, match count,
paging and skipped entries. Include any partial or stale warning. A verified empty layer succeeds. Exit 2 means
bad input or no match in a populated layer, 4 blocked, 5 unavailable and 6 unverifiable data.

Adapted from the Australian Government Department of Health, Disability and
Ageing [perinatal](https://www.arcgis.com/home/item.html?id=939ddcb462c04d96bffcb1de522478bc)
and [pelvic pain](https://www.arcgis.com/home/item.html?id=15bd35d39f134e7186becb5e9e8e22ad)
datasets under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Attribute the Department and indicate changes. See `references/source-notes.md`.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

The ArcGIS layer host returned HTTP 403 for robots.txt, so its crawler rules could not be verified.
