---
name: act-epa-registers
description: "Look up environmental authorisations and protection agreements on the Australian Capital Territory EPA public registers by number, party or activity. Includes status as published, dates and authorisation suburbs. Excludes document conditions, legal validity and compliance findings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/d/yntp-rvcu"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT EPA registers

Search the [environmental authorisations](https://www.data.act.gov.au/d/yntp-rvcu) or [environmental protection agreements](https://www.data.act.gov.au/d/pxch-cjvc) published by Access Canberra.

```bash
python3 skills/act-epa-registers/scripts/cli.py authorisations --number 1021
python3 skills/act-epa-registers/scripts/cli.py authorisations --suburb Hume --json
python3 skills/act-epa-registers/scripts/cli.py agreements --party "Icon Water" --json
```

- Select one register and one filter. Use exact numbers including leading zeros and suffixes. Match a party name or `--activity` (activity or agreement type) by case-insensitive fragment. Suburb is an exact authorisation filter. Missing suburbs are unknown and omitted from suburb matches.
- Quote the status as published, together with **all row warnings**. Some entries marked Current have elapsed end dates. Other labels are unclear or incomplete. Keep repeated entries, even if they look identical. Results cannot establish legal validity, compliance or the conditions in a document.
- For authorisations, report the register's Date and Cease/Expiry Date. For agreements, report Date Entered and Date Agreement Ceases. These are ACT calendar dates. `past_end_date` compares the end date with the day of retrieval in Australia/Sydney. Null means unknown.
- Include register name, source URL, update and retrieval times in UTC, warnings, matched and total row counts and missing suburb count where applicable. JSON reports paging completeness. The snapshot can lag changes. Flag `stale` snapshots over 45 days old.
- Exit 2 means invalid input or no match in a populated register. A verified empty register exits 0 with no results and legal status unknown. Missing time zone data exits 3, access or network failures 4 or 5, inconsistent or incomplete downloads 6. See [source notes](references/source-notes.md).

Credit Access Canberra, ACT Government. Authorisation data and its fixture subset use [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Share adaptations alike. Agreement data and its fixture subset use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI selects fields, normalises labels and dates and adds warnings. Code is MIT.

The ACT data portal’s robots.txt asks for one second between requests.
