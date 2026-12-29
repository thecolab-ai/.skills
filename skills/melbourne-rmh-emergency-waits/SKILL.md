---
name: melbourne-rmh-emergency-waits
description: "Check the Royal Melbourne Hospital emergency department in Parkville, Victoria, Australia. Read the estimated non-urgent wait from triage to seeing a doctor, patients waiting and being treated, and the dashboard update time. No individual forecasts, triage or advice."
license: MIT
compatibility: "Requires Python 3.10+, Melbourne timezone data and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "The Royal Melbourne Hospital"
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
  thecolab.source_url: "https://www.thermh.org.au/services/emergency/emergency-wait-times"
  thecolab.allowed_domains: "www.thermh.org.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Royal Melbourne Hospital emergency waits

Use from this folder to read the single [RMH Parkville emergency
dashboard](https://www.thermh.org.au/services/emergency/emergency-wait-times).

    python3 scripts/cli.py
    python3 scripts/cli.py --json

- Include the source URL, wait update time (`latest_data` in Melbourne
  with AEST or AEDT offset), UTC retrieval time and the full `notice`.
- Report the published hours and minutes range for less urgent patients
  between triage assessment and doctor treatment. Give patients waiting
  and patients being treated as separate counts. RMH gives no separate
  timestamp for those counts. The waiting room count alone does not
  measure department workload.
- RMH prioritises the sickest patients. The range is a guide. Never use
  it to predict an individual's wait or discourage seeking care. RMH
  says to call Triple Zero (000) in an emergency.
- One snapshot, no filters or paging. Never quote old figures on
  failure. Flag updates over 30 minutes old as historical. The skill rejects future
  times and ambiguous local timestamps. RMH specifies regular updates
  without an exact interval. The age limit is a local safeguard.

Exit 2 means invalid input, 3 missing time zone data, 4 blocked or
rate limited, 5 network failure and 6 unverifiable dashboard.

© The Royal Melbourne Hospital. Its [privacy and disclaimer
page](https://www.thermh.org.au/privacy-disclaimer) describes website
logging and disclaims liability for computer interference or damage.
No open reuse licence identified. Check permission before redistribution
or commercial reuse. See [source notes](references/source-notes.md).
