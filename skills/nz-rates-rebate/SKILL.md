---
name: nz-rates-rebate
description: "Retrieve New Zealand’s current rates rebate maximum, standard and SuperGold household income thresholds for the maximum rebate, rating and income years, council deadline, document checklist and application form links from Govt.nz. No calculations, personal eligibility checks or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Govt.nz (Public Service Commission)"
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
  thecolab.source_url: "https://www.govt.nz/browse/housing-and-property/getting-help-with-housing/getting-a-rates-rebate/"
  thecolab.allowed_domains: "www.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ rates rebate

Fetch a national summary for the current rating year from [Govt.nz](https://www.govt.nz/browse/housing-and-property/getting-help-with-housing/getting-a-rates-rebate/).

```bash
python3 skills/nz-rates-rebate/scripts/cli.py --json
```

- Omit `--json` for text. This site may refuse cloud servers. Use a home connection if blocked.
- Quote the NZD maximum and both household income thresholds **for the maximum rebate**. Income above these figures can still qualify for a smaller rebate. Include the before-tax income period, rating year and council deadline. The rating year and tax year are distinct.
- The council assesses the amount and eligibility. Rates, dependants, property ownership and living arrangements also matter. Link to the eligibility page for full conditions. Never decide entitlement, estimate payments or collect personal details.
- Return the checklist with its conditional requirements. Link to the listed forms. No PDFs, calculators, submissions or council-specific checks are performed.
- Use `application_notes` for Govt.nz wording on whose income is included, annual reapplication, delivery and who completes each declaration. The declaration keys match `form_links`. If `meta.partial` is true, identify missing notes from `meta.skipped` and leave those details unknown.
- One unpaged result combines three pages. `meta.sources` gives each URL, last update and UTC retrieval time. `latest_data` is the latest page update. Source dates use NZ calendar days.
- Attribute the New Zealand Crown and Govt.nz. [Copyright and attribution](https://www.govt.nz/about/the-govt-nz-website/using-this-website/copyright-and-attribution/) covers content under CC BY 4.0 unless excepted. Logos and photographs have separate restrictions. The Public Service Commission disclaims liability under the [terms of use](https://www.govt.nz/about/the-govt-nz-website/using-this-website/terms-of-use/).

See [source notes](references/source-notes.md) for cross-checks.

Govt.nz returned HTTP 404 for robots.txt, so no crawler rules were available.
