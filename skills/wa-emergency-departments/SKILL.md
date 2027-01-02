---
name: wa-emergency-departments
description: "Read Western Australia's metropolitan emergency department snapshot by hospital, including Perth triage category 4 average waiting minutes, patients waiting and total patients in ED. No personal wait estimates, triage or care recommendations."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "health"
  thecolab.source_owner: "WA Department of Health"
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
  thecolab.source_url: "https://www.health.wa.gov.au/Reports-and-publications/Emergency-Department-activity/Data?report=ed_activity_now"
  thecolab.allowed_domains: "www.health.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA metropolitan emergency departments

Use Python 3.10+ to read the [WA Health activity table](https://www.health.wa.gov.au/Reports-and-publications/Emergency-Department-activity/Data?report=ed_activity_now)
when your use is permitted under the terms below.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --hospital "Royal Perth"
```

- Omit the filter for the whole table. The local name filter ignores case and
  returns all substring matches. Check the full hospital names before quoting.
- Report the snapshot time in AWST (UTC+08:00 year round). `latest_data`
  is the table's time, interpreted in Perth local time. Retrieval is UTC.
- Keep the triage category 4 **average wait in minutes** separate from the
  counts of patients waiting to be seen and total patients in ED. WA Health
  describes these figures as a guide. Clinical urgency determines order.
  Never predict a person's wait, assign triage, rank hospitals or suggest
  where or when to seek care.
- Missing, changed or stale data means current figures are unknown. See
  [source notes](references/source-notes.md) for the freshness policy.

## Terms

[WA Health copyright](https://www.health.wa.gov.au/Global-Items/Copyright)
reserves rights to the State of Western Australia unless stated otherwise.
Apart from permitted fair dealing for private study, research, criticism or
review, reproduction or reuse requires written permission, including for
commercial use. The site permits unaltered links and grants no permission to
frame or reformat its material. Link to the source if reuse is unauthorised.
See also the [disclaimer](https://www.health.wa.gov.au/Global-Items/Disclaimer).

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live check.
