---
name: nz-clinical-trials
description: "Find clinical trials and other studies listing recruiting sites in New Zealand on ClinicalTrials.gov by city, condition, title or NCT ID. Registry data only, no eligibility, enrolment or medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "ClinicalTrials.gov, U.S. National Library of Medicine"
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
  thecolab.source_url: "https://clinicaltrials.gov/api/v2/studies"
  thecolab.allowed_domains: "clinicaltrials.gov"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ClinicalTrials.gov listings in New Zealand

Run from this skill directory. Filters run locally. Neither search text nor city is sent to the registry.

```bash
python3 scripts/cli.py --city Rotorua
python3 scripts/cli.py --search asthma --json
```

Omit both filters to read all matches. Combine them to narrow the results.
City must match the registry city or suburb exactly. Search matches part of
a study title, condition or NCT identifier. Both ignore case, macrons and quotes, and treat dashes as spaces.
Spaces and dashes within an NCT identifier are optional.
This covers ClinicalTrials.gov only, including observational studies.

Only report listings marked RECRUITING at both study and NZ location level.
Return the study link, status verification month and last update posting date.
Include the registry study type, phase labels and lead sponsor when listed.
Keep multiple phases and the registry value `NA` distinct from missing data.
Unreadable optional fields are null and named in `skipped`. The study
remains listed if its required fields and recruiting location are verified.
These are study dates, with no site confirmation date. Flag verifications
at least 12 calendar months old. Never infer availability or eligibility,
recommend studies or provide medical advice.

- Report matching studies versus all studies scanned, named skips and any
  partial warning. Counts are registry rows, not distinct physical sites.
  Keep each city and facility with its recruiting row count and any other
  statuses under the same label. Missing facility names are unknown.
- State the ClinicalTrials.gov processing timestamp (`latest_data`, no
  timezone inferred), retrieval time in UTC and source URLs. The
  [source notes](references/source-notes.md) describe filtering and date limits.

## Access and attribution

[robots.txt](https://clinicaltrials.gov/robots.txt) disallows automated access to this path and asks for one second between requests, including across runs.
Check that your use is allowed. [Terms and conditions](https://clinicaltrials.gov/about-site/terms-conditions)
apply on download and while retaining data. Attribute ClinicalTrials.gov,
a U.S. Government database. Keep distributed data current, show the processing
date and describe the changes. This lookup selects fields, filters studies
and sites, trims whitespace, groups matching labels, counts recruiting
rows and flags older records. No proprietary claims or promotional use of
email addresses. International copyright outside the US and its territories
and third-party rights may apply. No warranty. MIT covers the code.

A verified empty registry response exits 0 with `results: []`. Unreadable data still exits 6.
