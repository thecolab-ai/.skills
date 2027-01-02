---
name: perth-service-updates
description: "Search Perth, Western Australia Transperth service disruptions and planned changes for bus routes, rail lines and other listed services. Returns affected services, dates as printed and links. Excludes real-time departures and cannot confirm the year or current availability."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.place: "perth"
  thecolab.category: "transport"
  thecolab.source_owner: "Transperth, Public Transport Authority of Western Australia"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.transperth.wa.gov.au/Service-Updates"
  thecolab.allowed_domains: "www.transperth.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Perth service updates

Use the [Transperth listings](https://www.transperth.wa.gov.au/Service-Updates)
to look up advertised changes. Run from this skill directory with Python 3.10+.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --service Midland --json
python3 scripts/cli.py --service 403
```

Search whole words or phrases in **Services Affected** and notice titles,
ignoring case. Report title-only matches as such using `matched_fields`.
A purely numeric query only checks titles containing “Route” or “Routes”
to avoid matching a date. Use “Midland” to include lists like “Midland
and Thornlie-Cockburn Lines”.
Use a route number alone to include multi-route notices. A number like 403
will exclude 403X. Omit the filter for the full listing. Broad notices may
omit individual services. An unmatched service returns code 2.

- Give the title, listed services, printed dates and notice URL. State that
  dates are AWST (UTC+8) and **the year is unknown**. Report a missing end as
  unknown. Never infer the year from weekdays or the retrieval date.
- Do not claim a notice is currently in force or that services are unaffected.
  There is no update timestamp or guarantee that older changes have been
  removed. Check the linked detail for times and specific stops.
- Report distinct notices. A notice in both sections retains both categories.
  See [source notes](references/source-notes.md) for counts and tests.

[Terms of use](https://www.transperth.wa.gov.au/privacy) prohibit unlawful
use, interfering with others or overburdening the service. No open licence
assumed. The [disclaimer](https://www.transperth.wa.gov.au/disclaimer) says
Transperth cannot guarantee uninterrupted delivery, currency or accuracy.
