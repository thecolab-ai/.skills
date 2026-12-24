---
name: brisbane-accessible-parking
description: "Locate disability permit parking signs in Brisbane, Queensland, Australia. Look up Brisbane City Council accessible parking by street, suburb or map box with published sign text, direction and time restrictions. No live vacancies, bay counts or parking advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/disability-permit-parking-locations/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane accessible parking signs

Use Brisbane City Council's disability permit parking register to find
sign locations and read the published restriction text. This register
cannot establish how many bays are available or whether someone may park.

```bash
python3 skills/brisbane-accessible-parking/scripts/cli.py search --street Charlotte --suburb "Brisbane City"
python3 skills/brisbane-accessible-parking/scripts/cli.py search --suburb Wynnum --street "Bay Terrace" --json
python3 skills/brisbane-accessible-parking/scripts/cli.py search --street Tank --json
python3 skills/brisbane-accessible-parking/scripts/cli.py search --bbox 153.01,-27.48,153.04,-27.46 --limit 3 --format geojson
```

Combine a partial street name, exact suburb (both case insensitive) and
an inclusive WGS84 point-in-box filter. At least one is required. Filtering
is local. `--bbox` uses west,south,east,north in degrees. GeoJSON points
are longitude,latitude. Results are ordered by suburb, street and asset ID.
`--limit` defaults to 10 (1–1000). Check `meta.matched`, `returned` and
`complete` before reporting all matches.

- Count distinct **sign assets**. Multiple rows can represent one sign.
  `row_ids` lists the source records for each asset. The council publishes
  a monthly snapshot. Give the data date and retrieval time with the answer.
- Preserve sign status, direction, `additional_text` and `days_and_times`
  together. Times are local to Brisbane (AEST, UTC+10 year-round).
  Blank fields, missing days and literal “null” in restrictions mean unknown.
  Never infer unrestricted access or that a sign covers an entire street.
- `signtemporary`, `relatedsigns` and `multisignsegment` preserve the
  council's numeric sign flags. Other signs may apply. Check signs on site.

[Parking data](https://data.brisbane.qld.gov.au/explore/dataset/disability-permit-parking-locations/)
© Brisbane City Council, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit Council and indicate changes. The [portal terms](https://data.brisbane.qld.gov.au/terms/terms-and-conditions/)
apply to automatic access. robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md) for export and freshness checks.
