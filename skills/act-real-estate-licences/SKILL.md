---
name: act-real-estate-licences
description: "Look up ACT real estate agent licence and assistant agent registration numbers in Australia. Returns recorded licence types, classes and dates from the registers labelled after 1 July 2022. No current validity decision or name search."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Access Canberra"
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
  thecolab.source_url: "https://www.data.act.gov.au/d/rggi-3jr9"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT real estate licences and assistant registrations

Look up one eight-digit number in the [agent licence register](https://www.data.act.gov.au/d/rggi-3jr9)
or use `--register assistant` for the [salesperson register](https://www.data.act.gov.au/d/dmhu-fwjg)
covering assistant agents. Only the chosen register is searched. The ACT
portal receives the number. Names and contact details are excluded.

Run in this skill directory. These examples use corporate licences.

```bash
python3 scripts/cli.py 18400161 --json
python3 scripts/cli.py 18404364 --register agent --json
```

Include the register title and URL, register update (`meta.latest_data`)
and UTC retrieval time. Issue and expiry are Canberra calendar dates
(AEST or AEDT). The publisher describes the scheme after 1 July 2022.
Earlier issue dates can appear. Agent rows may include organisation type
and class. Missing classes and unusable dates are null.

Report every matching row. Even identical-looking rows can occur. Counts
refer to rows for this number. Never infer identity, current licence status
or authority to practise from these dates. A verified zero-row
lookup exits 0 with no results and leaves status unknown.
The lookup flags updates older than seven days and rejects incomplete results.

Credit Access Canberra under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Data is filtered and dates reformatted. See [source notes](references/source-notes.md).

The ACT data portal’s robots.txt asks for one second between requests.
