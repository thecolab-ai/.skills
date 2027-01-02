---
name: nz-electrical-workers
description: "Check a New Zealand electrician or electrical worker in the EWRB public register by registration number or exact surname. Returns displayed registration numbers, locality and the Licensed? flag. Excludes contact details, licence history and disciplinary findings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Electrical Workers Registration Board"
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
  thecolab.source_url: "https://kete.mbie.govt.nz/EW/EWPRSearch/"
  thecolab.allowed_domains: "kete.mbie.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Electrical worker register

Use the [EWRB public register](https://kete.mbie.govt.nz/EW/EWPRSearch/) only to find a licensed electrical worker or check a person's registration or licence. The register limits use under section 140 of the Electricity Act 1992. It also permits viewing licence history and checking discipline over the past three years, which this skill leaves to the linked record. No marketing, list building or unrelated reuse.

From the repository root, search by surname without wildcards.

```bash
python3 skills/nz-electrical-workers/scripts/cli.py --surname Brook --json
python3 skills/nz-electrical-workers/scripts/cli.py --surname Feather
```

For a known registration number, use `--number` instead of `--surname`. Supply class letters and digits, optionally separated by spaces or a dash. This differs from a practitioner ID.

Surname queries preserve macrons and convert typographic apostrophes and dashes to straight apostrophes and hyphens.
Use `--surname` with `--literal` to retain the original surname punctuation and internal spacing, for example when matching a curly apostrophe on the register.

- The query includes practitioners without a current licence. Quote the register's **Licensed?** value for each person. It does not specify which registration classes hold a current licence. A blank number or locality means unknown.
- The search cannot establish identity or authorisation for particular work. Keep the profile link with the result. Missing results cannot establish that someone is unlicensed.
- Report the returned row count and any skipped row numbers and reasons. A partial response cannot establish absence. The register supplies no independent total, so completeness is unknown. Its page generation time has no stated zone or register update date. Retrieval time is UTC.

The portal credits © Ministry of Business, Innovation and Employment. [EWRB copyright](https://www.ewrb.govt.nz/about-us/copyright/) permits reuse of its own site material with attribution and copyright acknowledgement, excluding linked sites. No general reuse permission is assumed for Kete. See [source notes](references/source-notes.md).
