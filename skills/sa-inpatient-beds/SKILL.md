---
name: sa-inpatient-beds
description: "Check SA Health’s last published count of patients waiting in emergency departments for inpatient beds at six Adelaide hospitals in South Australia. Read the general bed table's WFB, Occ and Base counts. No ED triage queues, predictions or free-bed estimates."
license: MIT
compatibility: "Requires Python 3.10+, system time zone data and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "SA Health, Government of South Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.sahealth.sa.gov.au/wps/themes/html/Portal/js/OBI_DATA/MHSDashboard_rwd.html"
  thecolab.allowed_domains: "www.sahealth.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide inpatient bed counts

Read the Inpatient Bed Status panel on the [SA Health ambulance dashboard](https://www.sahealth.sa.gov.au/wps/themes/html/Portal/js/OBI_DATA/MHSDashboard_rwd.html).
Use the skill directory. Omit the hospital for all six listings.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --hospital RAH
```

- The six codes are FMC, LMH, MH, NHS, RAH and TQEH. Other hospitals
  are outside this table. One unpaged snapshot gives the total hospital
  count and number returned.
- WFB counts patients in the emergency department who have been admitted
  and are waiting for a general bed. Patients waiting for initial assessment
  belong to a different queue.
- Report Occ (patients) and Base (beds) exactly as labelled, with the
  warning. The tooltips refer to overnight general wards. The
  [help page](https://www.sahealth.sa.gov.au/wps/wcm/connect/public+content/sa+health+internet/about+us/our+performance/our+hospital+dashboards/about+the+ambulance+service+dashboard/about+the+ambulance+service+dashboard)
  uses broader wording. Occ can exceed Base. Do not infer free beds,
  predict delays, recommend hospitals or make care decisions from this table.
- Give the hospital, dashboard link, panel timestamp (`latest_data`,
  Australia/Adelaide, ACST or ACDT) and UTC retrieval time. A dashboard
  alert or an unverifiable roster or timestamp makes counts unavailable.
- When a count is invalid, report the skipped hospital and affected fields
  from `skipped`. Other hospitals remain available with a partial warning.
  A request for the affected hospital alone returns an error.
- Check `stale` before reporting any figures. A panel timestamp older than 90
  minutes sets `stale` and `partial`. State that current counts are unknown
  and quote such figures only as a historical snapshot with its timestamp.
  Counts can change without a new panel timestamp. Individual reading times are unknown.
  `age_minutes` counts whole minutes since the panel refresh.

Credit © Government of South Australia, SA Health. The [copyright notice](https://www.sahealth.sa.gov.au/wps/wcm/connect/public+content/sa+health+internet/about+us/website+information/copyright)
permits reuse including commercial use under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
unless otherwise stated or limited by third-party rights. Include attribution,
link the licence and indicate changes (filtering, expanded hospital codes and
date formatting). Emblems and trademarks are excluded. See the [disclaimer](https://www.sahealth.sa.gov.au/wps/wcm/connect/public+content/sa+health+internet/about+us/website+information/disclaimer)
and [source notes](references/source-notes.md).
