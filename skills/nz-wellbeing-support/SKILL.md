---
name: nz-wellbeing-support
description: "Look up Access and Choice mental wellbeing support providers in New Zealand by name, address, coverage notes or map area. Returns Health NZ youth, GP, kaupapa Māori and Pacific service listings. No triage, recommendations, enrolment or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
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
  thecolab.source_url: "https://www.healthnz.govt.nz/health-topics/mental-health/where-to-get-help/wellbeing-support"
  thecolab.allowed_domains: "www.healthnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Access and Choice map

Read the national [Health NZ wellbeing support directory](https://www.healthnz.govt.nz/health-topics/mental-health/where-to-get-help/wellbeing-support).
[robots.txt](https://www.healthnz.govt.nz/robots.txt) disallows automated access to this path.
Check that your use is allowed. Run from this skill folder.

```bash
python3 scripts/cli.py --type maori --search Porirua
python3 scripts/cli.py --type youth --page 2 --json
python3 scripts/cli.py --type youth --bbox 174.8,-41.2,174.95,-41 --format geojson
```

- Types are `gp`, `maori` (Kaupapa Māori), `pacific` and `youth`. Omit
  for all. Search matches portions of names, addresses, services and notes,
  ignoring case, apostrophe style and macrons. Keep age, enrolment and area exclusions with
  the listing. A match can be an excluded area. Blank fields mean unknown.
- The bounding box uses inclusive local point containment in WGS84 decimal
  degrees, west, south, east, north. Split antimeridian boxes. Pins can
  represent mobile coverage. They do not establish premises or catchments.
- Pages contain up to 20 entries in map order, filtered locally. Follow
  `next_page` until null before claiming all matching pins. Cite the page
  update date and UTC retrieval time. Individual records have no timestamp
  and can be stale. Phone numbers are unverified source text.
- Directory lookup only. No diagnosis, triage, recommendations, emergency
  response, appointment access or decisions about eligibility.
- Credit © Health New Zealand | Te Whatu Ora or the Crown. Indicate filtering
  and formatting changes. [Copyright terms](https://www.healthnz.govt.nz/copyright)
  specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except
  photos, illustrations, logos and identified third-party works.

See [source notes](references/source-notes.md).

Optional contact fields can be null. Check `meta.partial`, `meta.skipped` and `meta.warnings` for invalid fields and skipped markers. Counts and pages cover readable markers.
