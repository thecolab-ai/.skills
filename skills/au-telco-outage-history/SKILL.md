---
name: au-telco-outage-history
description: "Search Australian historical Vodafone and Launtel outage registers by suburb, postcode, state or reference. Returns published major and significant local incidents, impact, dates and causes. No live network status or address checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Vodafone Australia and Launtel"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.vodafone.com.au/network/status/outage-register"
  thecolab.allowed_domains: "www.vodafone.com.au,outageregister.launtel.net.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian telco outage history

Look up past major and significant local outages in the
[Vodafone Australia register](https://www.vodafone.com.au/network/status/outage-register)
or [Launtel register](https://outageregister.launtel.net.au/).
**Historical only.** No live status, address checks or other providers.

```bash
python3 skills/au-telco-outage-history/scripts/cli.py launtel 7000
python3 skills/au-telco-outage-history/scripts/cli.py launtel '#1246'
python3 skills/au-telco-outage-history/scripts/cli.py vodafone 0800 --json
python3 skills/au-telco-outage-history/scripts/cli.py vodafone 4285 --json
```

Search by suburb or title substring, state or territory name or abbreviation,
literal four-digit postcode (keep leading zeros) or exact reference. Keep any #. Dash styles are interchangeable.
Full state names also find title and area matches such as Victoria Point in
Queensland. Check row warnings and use a code such as VIC for state-only matches.
Use `--json` for full fields including area lists, resolver and notes.
Results count explicit matches only. Wider incidents may omit locations
or have unspecified postcodes. Never infer service availability or
individual impact. Vodafone may refuse cloud requests. Try a home connection.

- Report the reference, source CSV, UTC retrieval time, entry dates in
  day/month/year and warnings. `latest_data` is the latest end,
  publication or correction date among readable records. For partial results
  report `skipped_count` and `skipped_ids` (references or CSV line numbers). No register
  revision date or freshness guarantee.
- Launtel prints AEST (UTC+10) and durations in hours. Vodafone prints
  hours and minutes without a time zone. Preserve reported durations
  and flag any conflicts. Do not repair dates or expand ambiguous postcode
  ranges. Keep service counts separate from premises, including estimates.
- © 2020 TPG Telecom Ltd. [Vodafone terms](https://www.vodafone.com.au/about/legal/online)
  allow saving a copy for your own information and research and limited
  non-commercial social media reproduction. Keep reproductions unchanged
  with the notice. Other use is restricted.
- © Launtel. The [register](https://outageregister.launtel.net.au/)
  offers a CSV download. No open licence was identified. Check permission
  before redistribution or commercial use.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for fixture and live checks.
`scripts/provenance.py` formats results.

Vodafone’s robots.txt excludes /documents/ but leaves this /content/dam/ CSV path open to general crawlers.
