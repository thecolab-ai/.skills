---
name: nz-disability-nasc
description: "Look up New Zealand Disability Support Services NASC providers and listed contact details by place or organisation, including contact link discrepancies. No referrals, eligibility, service boundaries or aged-care directory."
license: MIT
compatibility: "Requires Python 3.10+, IANA time zone data and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Ministry of Social Development, Disability Support Services"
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
  thecolab.source_url: "https://www.disabilitysupport.govt.nz/disabled-people/assessment-and-funding/needs-assessment-services"
  thecolab.allowed_domains: "www.disabilitysupport.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Disability Support Services NASC directory

Look up Needs Assessment and Service Coordination (NASC) providers and equivalents in the [Disability Support Services directory](https://www.disabilitysupport.govt.nz/disabled-people/assessment-and-funding/needs-assessment-services). Run from this folder.

```bash
python3 scripts/cli.py --search Hamilton
python3 scripts/cli.py --search "Hawke's Bay" --json
python3 scripts/cli.py --island south --search Blenheim
```

Search checks the area heading, provider name and published addresses, ignoring case, punctuation, spaces and macrons. Area matches appear first. Report `matched_fields` for searches. A street match alone may be in a different region. Use `--island north` or `--island south` to narrow results. Omit both filters to read the whole page. Results describe the published areas only. Do not infer catchments, choose a provider or make referrals.

Report the provider, area, source URL, page update in New Zealand calendar dates and UTC retrieval time. State returned versus readable entries, all skips and any partial issues. Missing or struck addresses are unknown. Entries with struck provider names or areas are skipped. Hidden or struck contact entries are withheld and flagged. Other contact text is displayed as published with spacing normalised. If an issue flags a phone or email link disagreement, explicitly mark that field unverified and do not use it to contact anyone. No link targets are offered as corrections. The optional `website` is the direct public link listed by MSD, unvisited and unverified. Hidden links and links containing query strings are withheld.

Crown copyright © Ministry of Social Development. [CC BY 4.0 with exclusions and disclaimer](https://www.disabilitysupport.govt.nz/about-us/legal-disclaimer). Credit the Ministry and identify extraction and reformatting. Logos, emblems, trademarks, photography, imagery and site design are excluded. Information can change without notice. MIT covers the code. See [source notes](references/source-notes.md).
