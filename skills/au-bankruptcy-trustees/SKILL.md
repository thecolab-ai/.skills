---
name: au-bankruptcy-trustees
description: "Search Australia’s AFSA Register of Trustees by name, firm, state or registration number. Returns bankruptcy trustee listings, practitioner statuses, first registration dates and profile links. No debtor records, deregistered list, identity checks or recommendations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Financial Security Authority"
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
  thecolab.source_url: "https://services.afsa.gov.au/insolvency-dashboard/practitioner/public/registered-trustee/search"
  thecolab.allowed_domains: "services.afsa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian bankruptcy trustee directory

Use only to look up professionals on the public [AFSA Register of Trustees](https://services.afsa.gov.au/insolvency-dashboard/practitioner/public/registered-trustee/search).
This excludes debtors, bankruptcy searches on individuals, deregistered
trustees, debt agreement administrators and corporate liquidators.

Run from this directory. Supply at least one of `--name`, `--firm`,
`--state` or `--number`. Name and firm match case-insensitive text
fragments, state is a two or three letter abbreviation and registration
number is exact. Filters combine and run locally.

```bash
python3 scripts/cli.py --firm Worrells --state VIC
python3 scripts/cli.py --firm "Grant Thornton" --json
```

- Report name, firm, registration number, primary operating district,
  first registration date, practitioner status and profile link together.
  The state refers to the primary district. Dates are calendar dates with
  no clock time or zone supplied.
- **The register includes suspended practitioners.** Never infer from an
  entry that a trustee can accept appointments. Check the linked profile
  for conditions and suspension details. Identity and suitability unknown.
- Cite AFSA, the directory URL and UTC retrieval time. Register update
  time unknown. Include totals and any skipped rows or unknown fields.
  A partial result can omit matches. An absent entry cannot establish
  deregistration. An empty source directory returns a successful empty result. Exit 2 means invalid input or no match in a populated directory, 4 blocked,
  5 network failure and 6 unverifiable data or incomplete search with
  no verified matches.

© Commonwealth of Australia. The directory footer states CC BY 4.0
except the Coat of Arms and where otherwise noted. Attribute AFSA and
note field selection, filtering and date formatting. AFSA's general
[copyright notice](https://www.afsa.gov.au/about-us/about-our-site/copyright)
restricts reuse to unchanged personal non-commercial or internal copies
with notice retained. No sales or traffic generation. Check permission
before redistribution or commercial use.

The [privacy policy](https://www.afsa.gov.au/about-us/about-our-site/privacy-policy)
identifies this register as publicly searchable. Follow the
[Online Services terms](https://www.afsa.gov.au/about-us/about-our-site/terms-and-conditions/terms-and-conditions-online-services)
including confidentiality, access and appointment requirements when
acting for another person. No marketing or bulk republication.
See [source notes](references/source-notes.md).
