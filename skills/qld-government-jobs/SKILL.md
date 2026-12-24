---
name: qld-government-jobs
description: "Look up one Queensland Government SmartJobs vacancy in Australia by its job ad reference. Returns agency, title, classification, location and posted and closing dates. No keyword search, salary calculation or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "employment"
  thecolab.source_owner: "Queensland Government"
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
  thecolab.source_url: "https://smartjobs.qld.gov.au/"
  thecolab.allowed_domains: "smartjobs.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland Government SmartJobs

Look up one [SmartJobs](https://smartjobs.qld.gov.au/) job ad reference
including the QLD prefix. Use the reference in the Job details table.
The service receives the reference. No keyword search, job applications,
attachments, contact details or pay estimates are included.

Run from the skill folder. Examples depend on live advertisements.

```bash
python3 scripts/cli.py QLD/702262/26 --json
```

Return the job URL, agency, title, classification, complete location
label and employment arrangement. Position status describes the role.
An advertisement does not establish that the job is still available.
Include posting date (`meta.latest_data`), closing date and UTC retrieval
time. Dates are Queensland calendar days, AEST UTC+10. Closing time is
unknown. An unavailable ad or a past closing date gives an error.

Credit the State of Queensland. The [Queensland copyright notice](https://www.qld.gov.au/legal/copyright/)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless
otherwise noted. Exceptions include logos, trade marks and third-party
material. Selected fields are reformatted. See [source notes](references/source-notes.md).
