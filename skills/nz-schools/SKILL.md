---
name: nz-schools
description: "Look up New Zealand schools from Ministry of Education data: search the school directory, find schools near a point, and see which mapped school enrolment zones cover a set of coordinates or whether a school has a zone at all. Use for 'what school zones is this place in', 'is this address in zone for' (needs coordinates), 'does this school have a zone', school rolls and locations. Does not rank schools, look up addresses, or confirm a place at a school."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.educationcounts.govt.nz/directories/list-of-nz-schools"
  thecolab.allowed_domains: "www.educationcounts.govt.nz, catalogue.data.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Schools

Use the read-only Python CLI to retrieve and filter records exposed by the official first-party source.
Every command supports `--json`, bounded requests, stable exit codes, source URLs and retrieval timestamps.

## Commands

```bash
# search schools and directory resources
python3 scripts/cli.py search QUERY --json
# find a school by Ministry number
python3 scripts/cli.py school ID --json
# discover schools near valid WGS84 coordinates
python3 scripts/cli.py near --lat VALUE --lon VALUE --json
# mapped enrolment zones that cover a point
python3 scripts/cli.py zone --lat VALUE --lon VALUE --json
# whether a school has a mapped zone; add --lat and --lon to test a point against it
python3 scripts/cli.py zone --school ID --json
# filter by region
python3 scripts/cli.py region NAME --json
# discover school changes since an ISO date
python3 scripts/cli.py changes --since YYYY-MM-DD --json
```

Add `--limit N` (1–100) to bound any command. Human output is the default.
Latitude must be between -90 and 90, longitude between -180 and 180, and `--since` must be a valid `YYYY-MM-DD` date. Invalid values fail before the nightly source download.

## Coverage and interpretation

- Directory fields are not school rankings or quality claims.
- No student-level or small-cell information is returned.

The Ministry publishes the Schools Directory as a nightly data.govt.nz DataStore resource. The
CLI reads that official resource and its modification timestamp, normalises directory fields,
and performs local search, region, Ministry-number and coordinate-distance queries. `changes`
reports opening dates present in the current directory with an explicit partial-coverage warning.

## Enrolment zones

`zone` reads the Ministry's own zone file. Always pass on these limits:

- **The school confirms enrolment.** The Ministry says the written description of a zone overrides the map, and that the mapped boundaries are approximate.
- **Zones overlap.** An address can be in several zones, or in none.
- **No result doesn't mean out of zone.** Some schemes have no map, and schools without an enrolment scheme have no zone.
- **Check `in_effect`.** `false` means the boundary starts later, on `effective_date`. The file doesn't show what applies until then. `null` means the file gives no start date.
- **Near an edge, ask the school.** `near_boundary` marks points within 50 metres of a boundary, and a warning names zones that the point only just misses. The 50 metres is this skill's choice, not the Ministry's.
- One school can have several zones, usually for different year levels. `zone_name` says which.

`zone --school ID` returns one `zone_status`:

| Value | Meaning |
|---|---|
| `mapped_zone` | the file has at least one boundary for the school |
| `scheme_without_mapped_zone` | the directory says it has a scheme, but there is no map |
| `no_enrolment_scheme` | the directory says it has no scheme, so no zone |
| `unknown` | no map, and the directory couldn't be read or doesn't say |

With a point as well, `point_in_mapped_zone` is `null` when the school has no mapped zone.

`zone` takes coordinates only, so `zone --address` exits 7. The first run downloads about 13 MB to `~/.cache/nz-schools` and reuses it for 24 hours.

## Access and terms

- robots.txt on educationcounts.govt.nz disallows automated access to the path that holds the zone file (`/*__data*`); check that your use is allowed. The CLI makes at most one download a day per machine.
- That site refuses some networks outside New Zealand. A block exits 4.
- Zone file: CC BY 3.0 NZ on its [data.govt.nz listing](https://catalogue.data.govt.nz/dataset/school-enrolment-zones), while the [website's general terms](https://www.educationcounts.govt.nz/site-info/privacy) say CC BY 4.0. Credit the Ministry of Education.

## Resources

- `scripts/cli.py` — canonical command entrypoint
- `scripts/enrolment_zones.py`, `scripts/mapinfo.py` — zone file download and MapInfo reader
- `scripts/test_contract.py` — deterministic repository contract audit
- `scripts/smoke_test.py` — parser fixture and bounded live probe
- `tests/fixtures/schools.json` — representative official-schema records
- `references/source-profile.json` — command schema, source allowlist and warnings
- `references/source-notes.md` — feasibility, provenance and source limits
