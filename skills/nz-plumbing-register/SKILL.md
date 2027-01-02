---
name: nz-plumbing-register
description: "Check New Zealand plumbers, gasfitters and drainlayers by PGDB licence number or name. Returns current licence classes, start and expiry dates, registration entries and flags for further details. Excludes contact information, history and eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Plumbers, Gasfitters and Drainlayers Board"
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
  thecolab.source_url: "https://pgdb-api.pgdb.co.nz/v1/Search/PublicRegister"
  thecolab.allowed_domains: "pgdb-api.pgdb.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ plumbing, gasfitting and drainlaying licences

Read current licence entries from the [Plumbers, Gasfitters and Drainlayers Board public register](https://www.pgdb.co.nz/for-consumers/search-the-register). Run from the repository root.

```bash
python3 skills/nz-plumbing-register/scripts/cli.py --name Feather
python3 skills/nz-plumbing-register/scripts/cli.py --name Brook --page 2 --json
```

For a known licence number use `--number` with its digits in place of the name and page. The CLI checks the result against the returned registration number. Names can match multiple people. The Board searches by name fragment, including people without a current licence entry. Report the page and total and use `meta.next_page` for later pages.

- Searches normalise macrons and dash styles. PGDB can return different people for straight and curly apostrophes. Page one checks both spellings separately. Report `matched_query` and the `alternate_search` count. Use the other spelling to see its entries. If only one spelling returns contacts it is selected automatically.
- If the alternate lookup fails, verified matches for the requested spelling remain available with `partial` set. A null alternate count means unknown. Respect any `alternate_search.retry_after`. An empty primary page and a failed alternate lookup return an error.
- Report `skipped_count` and `skipped` for unreadable contacts. A partial page cannot establish an absence of entries. `count_discrepancy` counts rows missing from the source response, separately from skipped contacts.
- Keep **registrations** and **licences** separate. Registration alone cannot establish that a practitioner holds a current licence. An empty list means no entry shown in that section. Employer registrations are omitted.
- For each licence, quote the class, source status code and label, dates and any listed suspension dates together with any pending, supervision, condition, suspension or outside-date flags. A listed date range alone cannot establish permission to work. A missing supervision note leaves supervision requirements unknown.
- Check identity and the full terms in the linked register. The lookup excludes condition text, supervisor names, endorsements, disciplinary findings, prior licences and contact details. Give no judgement on eligibility or suitability.
- Dates are calendar dates as displayed. The register gives no overall update timestamp. Give UTC retrieval time and source URL. See [source notes](references/source-notes.md).

© Plumbers, Gasfitters and Drainlayers Board. The [Board privacy statement](https://www.pgdb.co.nz/about-us/privacy-statement) explains the statutory public register and the information it makes available. No open reuse licence identified. Limit use to individual checks and keep queries private.

HTTP 204 on the first page exits 0 with no contacts listed. HTTP 204 on later pages and blank HTTP 200 replies are errors. Registration and licence status remain unknown.
