---
name: sa-emergency-departments
description: "Check SA Health’s metropolitan emergency department dashboard for South Australia. Read patients waiting, treatment counts and snapshot average waits by hospital. Excludes regional hospitals, predicted waits, triage and medical advice."
license: MIT
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "SA Health"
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
  thecolab.source_url: "https://www.sahealth.sa.gov.au/wps/themes/html/Portal/js/OBI_DATA/EDDashboard.html"
  thecolab.allowed_domains: "www.sahealth.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian emergency departments

Look up one or more Adelaide metropolitan EDs on the [SA Health dashboard](https://www.sahealth.sa.gov.au/wps/themes/html/Portal/js/OBI_DATA/EDDashboard.html).
Run from this directory with Python 3.10+, Australia/Adelaide zone data
and internet access.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --hospital RAH --json
```

Omit `--hospital` for all seven departments or use a hospital code or
case-insensitive part of its name. Both forms accept `--json`.
Report the hospital code, dashboard timestamp, source link and counts.
Use Adelaide local time (ACST or ACDT). UTC retrieval time appears separately.
**Check `meta.stale` before using any counts.** When true, lead with the
stale warning and snapshot age. Give figures only as historical readings
at the printed time. Current conditions are unknown.

- Waiting counts patients yet to be seen. Commenced treatment counts
  patients still in the ED who have started treatment. Treatment areas
  count general treatment spaces. They do not measure free beds.
- The average wait is **minutes from arrival to clinician assessment
  over the two hours ending at the snapshot, excluding high-priority cases**. The feed
  supplies decimals and the dashboard rounds for display. A null means
  unknown. Never predict an individual wait or recommend a hospital.
- The unpaged feed supplies one snapshot. JSON metadata gives its time
  (`latest_data`), `age_minutes` rounded up, total hospitals and matches.
  Readings over 60 minutes old are flagged stale. Readings older than
  six hours, missing hospitals, mixed times and dashboard notices fail
  explicitly. Report partial snapshots with skipped rows and hospital
  names. Repeated hospitals and rows with invalid counts or waits are
  withheld. No verified match in a partial snapshot exits 6.
  See [source notes](references/source-notes.md).

## Reuse

Credit © Government of South Australia, SA Health. The [copyright notice](https://www.sahealth.sa.gov.au/wps/wcm/connect/public+content/sa+health+internet/about+us/website+information/copyright)
permits commercial and other use under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
subject to specific notices and third-party rights. Link the licence and
identify changes such as filtering and expanded labels. Emblems and
trademarks require approval. See [terms of use](https://www.sahealth.sa.gov.au/wps/wcm/connect/public+content/sa+health+internet/about+us/website+information/disclaimer).
