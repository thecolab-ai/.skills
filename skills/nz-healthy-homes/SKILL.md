---
name: nz-healthy-homes
description: "Retrieve New Zealand Tenancy Services guidance on healthy homes standards for rental properties. Look up heating, ventilation, insulation, moisture ingress and drainage, draught stopping, exemptions or compliance statement requirements. Returns official page text and dates. Does not determine compliance, calculate heating capacity or give legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Tenancy Services (Ministry of Business, Innovation and Employment)"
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
  thecolab.source_url: "https://www.tenancy.govt.nz/healthy-homes/"
  thecolab.allowed_domains: "www.tenancy.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ healthy homes standards

Read one [Tenancy Services](https://www.tenancy.govt.nz/healthy-homes/) topic at a time. Use `heating`, `insulation`, `ventilation`, `moisture` (includes drainage), `draught`, `exemptions` (general exemptions) or `statement` (compliance statement).

```bash
python3 skills/nz-healthy-homes/scripts/cli.py ventilation --json
python3 skills/nz-healthy-homes/scripts/cli.py exemptions --json
```

Omit `--json` for text. Each lookup reads the topic and the [general disclaimer](https://www.tenancy.govt.nz/about-tenancy-services/disclaimer/) with a five-second pause. Allow five seconds between commands for the [site crawl delay](https://www.tenancy.govt.nz/robots.txt).

- Give the source link, page update date and UTC retrieval time. Keep conditions, exceptions and examples with the text they qualify. Check both the specific standard and general exemptions when relevant.
- Report the site's wording as guidance dated to the page update. The CLI does not check legislative changes or decide whether a property complies. It leaves out images, tools, forms and linked documents. Never infer a climate zone from the omitted map.
- Credit the Tenancy Services website and retain the applicable disclaimer in `meta.general_disclaimer` when reproducing material. The CLI returns the disclaimer with its own source and dates.

## Reuse

[Tenancy Services copyright](https://www.tenancy.govt.nz/about-tenancy-services/copyright/) permits personal or non-commercial reproduction with clear website attribution and applicable disclaimers. The material must not be sold or used inappropriately or misleadingly. Do not assume commercial reuse rights. Images and trademarks require written permission. Third-party material is excluded.

See [source notes](references/source-notes.md) for parsing and error handling. Run `scripts/test_contract.py` with Python for offline checks and `scripts/smoke_test.py` to check a live topic and disclaimer.
