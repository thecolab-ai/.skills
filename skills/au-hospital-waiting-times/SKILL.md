---
name: au-hospital-waiting-times
description: "Look up historical Australian hospital waiting times from AIHW MyHospitals by financial year. Find hospital codes, median elective surgery waits by procedure, specialty or urgency, and the percentage starting emergency treatment on time by triage category. Excludes live queues and individual estimates."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Australian Institute of Health and Welfare"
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
  thecolab.source_url: "https://myhospitalsapi.aihw.gov.au/api/v1/reporting-units"
  thecolab.allowed_domains: "myhospitalsapi.aihw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian hospital waiting times

Find the exact campus in AIHW MyHospitals and use its code to retrieve
historical indicators. Run with Python 3.10+ and network access from here.

```sh
python3 scripts/cli.py search "Royal Melbourne"
python3 scripts/cli.py surgery H0371 --year 2026 --filter knee --json
python3 scripts/cli.py emergency H0632 --year 2026
```

Search accepts a name fragment, words in any order (e.g. `St Vincent’s Darlinghurst`)
or an exact code. The directory includes closed and private hospitals. A listing
does not guarantee indicators are published. Each command accepts `--json`.

The required year for indicators is the Australian financial year **ending**
30 June. For example, 2026 covers 1 July 2025 to 30 June 2026.

- Surgery gives median waiting time in days by procedure, specialty or urgency.
- Emergency gives the percentage starting treatment within the recommended
  time for each triage category. It cannot give a current wait in minutes.

Both indicators accept an optional case-insensitive `--filter` substring of
the group name. Check all returned labels since “urgent” can also match
“non-urgent”. Keep the category, campus, period and any caveats, proxy and
dataset notes with each value. Suppressed results have a null value and the original marker such as NP.
Caution-flagged results (such as `81%*` with marker `*`) keep their
published value alongside their caveat. Never interpret these as zero.
Where present, `peer_group` and `peer_value` are AIHW's published comparator
for the same group and period. Keep these separate from the hospital value.
If `partial` is true, report `skipped_count` and the names in `skipped`.

JSON includes the source URL, UTC retrieval time, source count before local
filtering, match count and AIHW upload date. The source date (`latest_data`)
is the financial year end for published indicators or the upload date for the directory.
Dates are calendar dates. AIHW supplies no time zone on its upload date.
An empty AIHW result with verified counts returns an empty list. An empty
indicator extract gives `requested_period_end` and omits `latest_data`.
A filter miss on populated data exits 2 and incomplete extracts fail. Uploads older than
400 days carry a warning. See [source notes](references/source-notes.md).

## Reuse

Credit © Australian Institute of Health and Welfare, MyHospitals, and identify
the period, source link and any changes. The [MyHospitals API page](https://www.aihw.gov.au/hospitals/other-resources/myhospitals-api)
references CC BY 3.0 with inconsistent version text. The [general copyright
page](https://www.aihw.gov.au/copyright) says CC BY 4.0 with exclusions and
gives specific notices precedence. Both licences allow commercial reuse
with attribution. Check the applicable notice before redistribution.
