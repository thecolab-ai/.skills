---
name: qld-school-directory
description: "Look up schools in Queensland, Australia by school name, locality, postcode, centre code or map box. Find state and non-state school types, year levels, addresses and department profile links. No catchments, enrolment eligibility or places."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "education"
  thecolab.source_owner: "Queensland Department of Education"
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
  thecolab.source_url: "https://schoolsdirectory.eq.edu.au/"
  thecolab.allowed_domains: "schoolsdirectory.eq.edu.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland Schools Directory

Look up state and non-state schools using the Department of Education's
public directory. Return school type, centre type, year levels, physical
address and profile link. Directory entries do not establish enrolment
eligibility, catchments, places or current opening.

```bash
python3 skills/qld-school-directory/scripts/cli.py search --locality Allora
python3 skills/qld-school-directory/scripts/cli.py search --postcode 4701 --sector non-state --limit 3 --format json
python3 skills/qld-school-directory/scripts/cli.py search --name "Brisbane State High" --json
python3 skills/qld-school-directory/scripts/cli.py search --sector state --bbox 151.97,-28.05,152,-28 --format geojson
```

- Supply a partial name, exact physical address locality or postcode,
  exact four-character `--code` (keep leading zeros) or map box.
  Combine filters to narrow results. Text ignores case. Both sectors
  are searched unless `--sector state` or `--sector non-state` is set.
  Non-state includes independent and Catholic schools.
- `--bbox` uses inclusive WGS84 west,south,east,north in degrees and
  GeoJSON uses longitude,latitude. Results are ordered by name then code.
  Limit defaults to 10 (1–2000). Give matched and returned counts and
  check `meta.complete` before reporting all matches.
- Coverage follows the directory's default school lists. Separate
  outdoor and environmental education centres are excluded. There is
  no search for future schools, associated programmes or extra campuses.
  The department also lists Norfolk Island Central School.
- An unmatched filter exits 2. That does not show a school is closed.
  A homepage that states zero schools for a sector exits 6.
- No update date is published in these feeds. Give the UTC retrieval
  time and state that freshness is unknown. Use the profile links for
  source attribution. Staff and personal contact details are omitted.

[Schools Directory](https://schoolsdirectory.eq.edu.au/), © State of
Queensland (Department of Education) 2026.
[Copyright statement](https://qed.qld.gov.au/copyright-statement) gives
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise
specified, excluding personal information, branding, third-party and
separately licensed material. Keep the copyright notice, credit the
department with the publication year and indicate changes. The robots
file returned HTTP 403, so its directives could not be verified.
See [source notes](references/source-notes.md).
