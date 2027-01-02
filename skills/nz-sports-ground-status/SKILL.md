---
name: nz-sports-ground-status
description: "Look up New Zealand sports ground and field status labels, notes and published inspection dates in Selwyn, Marlborough and Whangārei. Dates may be old or unknown. No game cancellations, play decisions or confirmation of current conditions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,marlborough,northland"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Selwyn, Marlborough and Whangārei district councils"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.selwyn.govt.nz/recreation-And-facilities/sports-ground-closures"
  thecolab.allowed_domains: "www.selwyn.govt.nz,www.marlborough.govt.nz,www.wdc.govt.nz,services1.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sports ground status

Read the **labels published by a council**. Current playability, game
cancellations and today's access are unknown. Run from this directory.
All queries accept `--json` and an optional `--search` substring of the
ground or field name. Case, macrons and quotes are ignored. Slashes,
commas, parentheses and dashes separate words. `&` matches `and`.
Check the full field name as a substring can match several numbered fields.

```bash
python3 scripts/cli.py selwyn
python3 scripts/cli.py marlborough --search Endeavour --json
python3 scripts/cli.py whangarei --search "William Fraser" --json
```

- Selwyn shows ground, status, notes and sports. Keep restrictions with
  the label. The page generation time does not date the status.
- Marlborough has no status timestamp. The council describes weekday
  updates by noon, excluding public holidays. A blank park status is
  unknown even if the page heading says Open. This site refuses some
  cloud servers with HTTP 405. Run from a home connection if blocked.
- Whangārei's winter sports layer shows one field per record. Include the
  field name and `inspection` timestamp (Pacific/Auckland) or say unknown.
  Dates can be months old. `latest_data` is the latest dated inspection
  among matches only. A missing ground name remains null. Non-council
  contact numbers are omitted.

Quote `listed_status`, notes, sports, inspection date or unknown,
`conditions`, council copyright, source URL and retrieval time (UTC).
For Whangārei include `data_url` too. Report `returned` out of `total`
before filtering. If `partial`, name and count `skipped` source records
and matching `unknown_status` listings. Report incomplete coverage if
`paging_complete` is false. A search miss with skipped rows exits 6. No match or missing label never means closed.

## Reuse

- [Selwyn copyright](https://www.selwyn.govt.nz/home/site-details/copyright)
  allows unaltered use with source and copyright acknowledged. Exclusions
  include third-party content and protected flags and emblems.
- [Marlborough terms](https://www.marlborough.govt.nz/terms-and-conditions-of-use)
  allow personal non-commercial use and necessary reproduction for a site
  task. Acknowledge source and copyright and reproduce accurately without
  misleading use. Respect third-party rights.
- [Whangārei copyright](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright)
  allows personal informational non-commercial use. The [map terms](https://www.arcgis.com/home/item.html?id=caf5684b79c34380bb2a8b4d0dca1bba)
  describe indicative information only, require independent verification
  and include warranty exclusions, waiver and indemnity provisions.

See [source notes](references/source-notes.md).

Marlborough robots.txt asks for seven seconds between requests, Selwyn excludes query strings, Whangārei leaves the status page accessible and ArcGIS returned HTTP 403 for robots.txt.

An empty Whangārei layer requires both queries to agree. A header-only council table is unverified and exits 6. Conditions remain unknown.
