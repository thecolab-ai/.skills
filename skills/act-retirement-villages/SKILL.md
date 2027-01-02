---
name: act-retirement-villages
description: "Find retirement villages listed by Access Canberra in the Australian Capital Territory by suburb, name or reported operator. Returns street, phone and website listings. Excludes vacancies, postcodes, pricing, care assessments and legal status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Access Canberra"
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
  thecolab.source_url: "https://www.data.act.gov.au/Land-Planning-and-Housing/Villages-that-operate-under-the-Retirement-Village/7qrk-iwxd"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT retirement village directory

Look up villages in the [Access Canberra directory](https://www.data.act.gov.au/d/7qrk-iwxd) of villages operating under the Retirement Villages Act 2012. The villages supplied the listings.

```bash
python3 skills/act-retirement-villages/scripts/cli.py --suburb Narrabundah
python3 skills/act-retirement-villages/scripts/cli.py --operator Goodwin --json
python3 skills/act-retirement-villages/scripts/cli.py --name "The Grange" --json
```

Choose one exact suburb, village name fragment or operator fragment. Matching ignores case, accents, quotes and dash styles. Village names also ignore spaces and full stops. Give the village name, street, suburb, published phone, website and reported operator when available. Preserve website text as supplied. Do not follow the links automatically.

- Quote the snapshot and UTC retrieval time with the source. Village contact details can change independently. No availability, care services, costs, legal status checks or recommendations.
- Operator data is incomplete. Include the missing count, particularly for searches by operator. A null value means unknown. Never infer the operator from a website. Postcodes are excluded due to inconsistencies in the directory.
- JSON `results` contains matching entries. `meta` includes the UTC dataset update as `latest_data`, retrieval time, source URL, directory size, matched and missing operator counts and paging completeness. Report `skipped_count` and the affected listings from `skipped`. A miss with skipped records exits 6.
- Exit 2 means bad input or no matching entry in this snapshot. Exit 4 indicates blocked or rate limited, 5 a network error and 6 an unverifiable snapshot.

[ACT copyright terms](https://www.act.gov.au/copyright) generally apply CC BY 4.0 to government material and exclude third-party content without an express licence. The village-supplied data has no explicit dataset licence. Check authorisation before reuse including commercial publication. See [source notes](references/source-notes.md).

The ACT data portal’s robots.txt asks for one second between requests.
