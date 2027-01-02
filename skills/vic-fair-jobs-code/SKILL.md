---
name: vic-fair-jobs-code
description: "Search Victoria’s Fair Jobs Code supplier registers in Australia by company, trading name, ABN or certificate number. Look up certificate status, issue and expiry dates or applications received. Excludes eligibility and compliance judgements."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "jobs"
  thecolab.source_owner: "Victorian Department of Jobs, Skills, Industry and Regions"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://discover.data.vic.gov.au/dataset/fair-jobs-code-registers"
  thecolab.allowed_domains: "discover.data.vic.gov.au,fjc-vic-gov.my.salesforce-sites.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria Fair Jobs Code registers

Use the [pre-assessment certificate register](https://www.buyingfor.vic.gov.au/fair-jobs-code-pre-assessment-certificate-register)
for certificate details. Use the [application register](https://www.buyingfor.vic.gov.au/fair-jobs-code-application-register)
for application type and date received. A renewal application does not
establish that a new certificate was issued.

```bash
python3 scripts/cli.py certificates --certificate FJC-221013-255
python3 scripts/cli.py certificates --abn '12 377 614 012' --json
python3 scripts/cli.py applications --name 'Queensland University of Technology' --json
```

- Search either register by part of an entity, business or trading name
  (case insensitive) or an exact 11-digit ABN. The full FJC number works
  only with certificates. Use one filter. All matching happens locally.
- Report the entity, ABN, status, issue and expiry together for certificates.
  Check warnings for records with incomplete ABNs. Leave these as published.
  No match exits 2 and does not prove absence, non-compliance or eligibility.
- Each query checks a single export with no independent total. `paging_complete`
  means the file was read. Report `matched`, `returned` and `truncated` together.
  The first 20 matches in file order are shown. Set `--limit` from 1 to 100.
- Dates are YYYY-MM-DD, Australia/Melbourne. `latest_data` is the newest
  issue or receipt date across that file. Export update time is unknown.
  A gap over 30 days raises a warning. Retrieval times are UTC.

## Access and attribution

Credit the Victorian Department of Jobs, Skills, Industry and Regions,
[Fair Jobs Code Registers](https://discover.data.vic.gov.au/dataset/fair-jobs-code-registers),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The skill filters
the CSVs and reformats dates. The register pages disclaim warranties.
[robots.txt](https://fjc-vic-gov.my.salesforce-sites.com/robots.txt) disallows
automated access to this path. Check that your use is allowed.

See [source notes](references/source-notes.md) for export and test details.
