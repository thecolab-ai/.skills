---
name: auckland-water-charges
description: "Look up Watercare residential water and wastewater prices in Auckland, New Zealand. Returns rates per 1,000 litres, annual per-meter or unmetered dwelling charges and published wastewater percentages including apartments. Excludes bill calculations, growth charges, business rates and individual accounts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Watercare Services Limited"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.watercare.co.nz/residents/accounts/how-residential-charges-work"
  thecolab.allowed_domains: "www.watercare.co.nz, assets.watercare.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Water Charges

Run from this skill folder to look up all residential service charges in
Watercare's [current price sheet](https://www.watercare.co.nz/residents/accounts/how-residential-charges-work).

```bash
python3 scripts/cli.py --json
```

- Report the effective date (`meta.latest_data`, Pacific/Auckland), the
  PDF URL, UTC retrieval time and Watercare attribution. The page links to
  earlier price sheets too. Only the current residential link is read.
- Quote each NZD amount including GST with its printed basis. Preserve the
  distinction between water and wastewater volumes, annual charges per
  meter and annual charges per dwelling without a metered water supply.
- Include the wastewater volume rule with the apartment exception. Other
  exceptions may apply. Quote any `billing_rule` from the linked residential
  page with its charge. The standard outdoor allowance describes water
  already excluded from the standard wastewater volume. Never deduct it
  again or apply it to apartments. No eligibility decisions or calculated bills.
- `total` covers the service charges on page one. Infrastructure growth
  charges, business rates and other fees are outside scope. If the current
  sheet cannot be verified, report prices unknown. For a partial result,
  give the `skipped_count` and names in `skipped` and report those rates unknown.

© Watercare Services Limited. [Terms of use](https://www.watercare.co.nz/home/about-us/our-organisation/terms-of-use)
permit personal, informational or non-commercial use. Reproduce accurately
in context and acknowledge the source and copyright. Commercial use
requires permission. Third-party material is excluded.
See [source notes](references/source-notes.md).
