---
name: wellington-hospital-parking
description: "Check New Zealand visitor parking charges, free periods and parking directions at Wellington Regional Hospital, Hutt Hospital or Kenepuru Community Hospital. No live spaces, fee calculator or medical information."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "wellington"
  thecolab.category: "transport"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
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
  thecolab.source_url: "https://www.healthnz.govt.nz/hospitals-services/hospitals/wellington-hutt-and-kapiti/wellington-regional-hospital"
  thecolab.allowed_domains: "www.healthnz.govt.nz,creativecommons.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington region hospital parking

Run from the skill folder. [robots.txt](https://www.healthnz.govt.nz/robots.txt)
disallows automated access to this path. Check that your use is allowed.

```sh
python3 scripts/cli.py wellington --json
python3 scripts/cli.py hutt
python3 scripts/cli.py kenepuru --json
```

- [Wellington Regional](https://www.healthnz.govt.nz/hospitals-services/hospitals/wellington-hutt-and-kapiti/wellington-regional-hospital)
  includes mobility spaces and separate Cancer Society arrangements.
- [Hutt](https://www.healthnz.govt.nz/hospitals-services/hospitals/wellington-hutt-and-kapiti/hutt-hospital)
  lists the building entrance and duration conditions.
- [Kenepuru Community](https://www.healthnz.govt.nz/hospitals-services/hospitals/wellington-hutt-and-kapiti/kenepuru-community-hospital)
  has a short general parking statement.

Report the full fee wording including any free period and qualifying conditions.
Use NZD and Pacific/Auckland time. Keep directions and exceptions with the
relevant hospital. No fee calculations, space availability or linked maps.
The sections are undated. Include the source URL, attribution and UTC retrieval
time. Current charges and changes are unknown. JSON counts all returned
parking subsections. Invalid selections, incomplete or blocked pages give errors.

© Health New Zealand | Te Whatu Ora. Selected paragraphs regrouped and spacing
normalised under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[Copyright exceptions](https://www.healthnz.govt.nz/copyright) include photos,
illustrations, logos and third-party material. No endorsement implied.
See [source notes](references/source-notes.md).
