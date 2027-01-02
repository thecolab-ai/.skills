---
name: nz-certified-hospitals
description: "Look up New Zealand public and private hospital certification records by facility name, town or service type. Returns listed beds, services, provider, auditor and certificate end date. No live bed availability, wait times, care advice or rest home directory."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Ministry of Health"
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
  thecolab.source_url: "https://www.health.govt.nz/regulation-legislation/certification-of-health-care-services/certified-providers/public-hospitals"
  thecolab.allowed_domains: "www.health.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Certified hospitals in New Zealand

Use the Ministry of Health registers of [public](https://www.health.govt.nz/regulation-legislation/certification-of-health-care-services/certified-providers/public-hospitals)
and [private](https://www.health.govt.nz/regulation-legislation/certification-of-health-care-services/certified-providers/private-hospitals)
hospital premises. The Ministry labels private records “NGO Hospital”.
Run one sector per lookup from the skill folder.

```bash
python3 scripts/cli.py public --name "Waikato Hospital"
python3 scripts/cli.py private --city Auckland --service Maternity --json
```

- Supply at least one filter. Name is a substring of the premises name.
  Town/city and individual service labels must match in full. Filters combine
  and ignore punctuation, spacing, case and macrons. A town can differ from
  its wider region. Keep separate premises separate, including leased space.
- Report the premises name, services, address, legal provider, sector, source
  and certificate end date. Preserve the Ministry's DHB label as printed.
  Total beds apply across the premises. Do not assign them to one service
  or infer vacancies, staffed beds or hours.
- Dates are NZ calendar dates. Flag past end dates. No record proves current
  certification or ongoing services. Numeric period labels mean months.
  Keep text labels such as “No change” as printed. Retrieval time is UTC.
- Each download is one unpaged CSV. Report the matches and file total.
  The file supplies no release date or independent total. Its currency and
  coverage are unknown. See [source notes](references/source-notes.md).

Credit Manatū Hauora, Ministry of Health, link to the original and
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), and identify
filtering and reformatting. The [Ministry's copyright terms](https://www.health.govt.nz/about-this-site/copyright)
apply unless otherwise specified and exclude third-party content, photos,
graphics, trademarks and logos.
