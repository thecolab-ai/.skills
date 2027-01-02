---
name: nz-doc-community-fund
description: "Check New Zealand DOC Community Fund grant awards for 2025 and 2026 by project, recipient or DOC region. Returns NZD excluding GST and published project descriptions. No open rounds, eligibility or payments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Department of Conservation (NZ)"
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
  thecolab.source_url: "https://www.doc.govt.nz/get-involved/funding/doc-community-fund/successful-applications-2026/"
  thecolab.allowed_domains: "www.doc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# DOC Community Fund awards

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py 2026 --search kokako
python3 scripts/cli.py 2025 --region Nationwide --json
python3 scripts/cli.py 2026 --region "Lower North Island" --search Chatham
```

Choose the [2025](https://www.doc.govt.nz/get-involved/funding/doc-community-fund/successful-applications-2025/)
or [2026](https://www.doc.govt.nz/get-involved/funding/doc-community-fund/successful-applications-2026/)
historical round. Omit filters to see all awards and region spellings.
Search matches part of a project title or applicant name. Region must
match DOC's full label. Both ignore case, apostrophes and macrons. No match is an error.

Return applicant, project title, description, region and amount awarded
in NZD excluding GST. These are awards, with no payment or project status
information. JSON includes matched and listed counts, the sum of **all**
project rows in that round, source link and UTC retrieval time.
`latest_data` is the funding round year only.

Credit the Department of Conservation (NZ) and link to the source.
Under [DOC's copyright terms](https://www.doc.govt.nz/footer-links/copyright/)
Crown material is CC BY 4.0 unless otherwise identified. Reproduce
accurately and in context. Third-party material, logos, trademarks,
protected emblems and design elements are excluded. Rows are extracted,
filtered and summed. MIT covers code. See [source notes](references/source-notes.md).
