---
name: nelson-trail-status
description: "Check Nelson City Council mountain bike trail status labels and access notes in New Zealand. Search by track, trail group, closure label or text in access notes. Dated council listings only. Short closures can be missing and access is unconfirmed."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "nelson"
  thecolab.place: "nelson"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Nelson City Council"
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
  thecolab.source_url: "https://www.nelson.govt.nz/5community/2recreation/cycling-and-walking/trail-status"
  thecolab.allowed_domains: "www.nelson.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nelson mountain bike trail status

For personal, non-commercial use, check [Nelson City Council's trail table](https://www.nelson.govt.nz/5community/2recreation/cycling-and-walking/trail-status) for a dated status label and further information. This site refused a cloud connection during verification. Run it from a home connection if blocked. Leave at least seven seconds between requests.

```bash
python3 scripts/cli.py --group Marsden
python3 scripts/cli.py --trail Kopiko --json
python3 scripts/cli.py --label closed --json
python3 scripts/cli.py --note "Glider Road" --json
```

Omit filters for the full single table. Combine part of a trail name, a full group name, the label open or closed, and text in Further Information. Search ignores case, macrons, quotes and dash variants. Trail names also match without parentheses and accept codes such as P-51. Keep the group with each name because similar labels occur in different groups.

Show the council update date (NZ local), UTC retrieval time, source URL and all notes alongside the trail label. A blank or dash means no note displayed. Road and access restrictions can accompany an Open trail. The council updates on status changes and warns that closures under 24 hours may be missing. Highlight updates over 30 days old. Present access and safety remain unknown. Follow on-site signs.

[© Nelson City Council](https://www.nelson.govt.nz/terms-conditions/copyright). The council allows viewing, printing individual pages and downloading a single copy for personal, non-commercial use. Reproduction or modification requires prior written consent. Do not redistribute results. See [source notes](references/source-notes.md).

A dated table with intact headers can list no trails. The result warns about empty groups and keeps the trails in other groups. Status in an empty group remains unknown. For partial results give the skipped count, groups and names. Avoid inferring a status for skipped trails.
