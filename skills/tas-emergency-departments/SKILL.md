---
name: tas-emergency-departments
description: "Read published emergency department average waiting time bands for non-critical cases over the last two hours at four public hospitals in Tasmania, Australia. Includes reported activity and local update time. No individual forecasts, triage or care recommendations."
license: MIT
compatibility: "Requires Python 3.10+, system timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "health"
  thecolab.source_owner: "Tasmanian Department of Health"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.health.tas.gov.au/patients/going-hospital/emergency-departments/emergency-department-waiting-times-tasmanias-public-hospitals"
  thecolab.allowed_domains: "www.health.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmanian emergency department wait displays

Use the [Department of Health dashboard](https://www.health.tas.gov.au/patients/going-hospital/emergency-departments/emergency-department-waiting-times-tasmanias-public-hospitals) for one hospital at a time. Choose `hobart` (Royal Hobart), `launceston` (Launceston General), `mersey` (Mersey Community) or `north-west` (North West Regional). The site can return blank pages outside Australia. Use an Australian connection.

```bash
python3 skills/tas-emergency-departments/scripts/cli.py hobart --json
python3 skills/tas-emergency-departments/scripts/cli.py north-west
```

Include the **non-critical cases** scope and **preceding two hours** averaging window with the exact wait label, separate activity indicator and local update time. The department describes these as general guidance only. The average cannot predict a patient's wait or order of treatment. Do not rank hospitals, triage symptoms or suggest delaying care.

With `--json`, read `results` and `meta` for the hospital page, scope link, publisher, record count, paging flag and UTC retrieval time. `latest_data` is the source update timestamp in Australia/Hobart with AEST or AEDT offset. The CLI rejects readings over 30 minutes old as a local freshness check. An error means unknown. See [source notes](references/source-notes.md).

© Tasmanian Government. The [copyright notice](https://www.tas.gov.au/codi) permits non-commercial download, printing and reproduction acknowledging the owner and source location. Other uses require permission unless separately authorised.
