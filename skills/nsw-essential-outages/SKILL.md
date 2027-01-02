---
name: nsw-essential-outages
description: "Look up regional NSW power outages in Australia from Essential Energy’s Current and Future feeds by incident ID or map locality label. Gives customer counts, reported reasons, times and estimates. Excludes exact addresses, confirmed restoration and advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Essential Energy"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.essentialenergy.com.au/outages-and-faults/power-outages"
  thecolab.allowed_domains: "www.essentialenergy.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Essential Energy current and future incidents

Read one list from [Essential Energy's outages map](https://www.essentialenergy.com.au/outages-and-faults/power-outages). Use Python 3.10+ and Australia/Sydney time zone data.

```bash
python3 skills/nsw-essential-outages/scripts/cli.py --json
python3 skills/nsw-essential-outages/scripts/cli.py --type unplanned
python3 skills/nsw-essential-outages/scripts/cli.py --future --label Brushgrove --json
```

Default to Current. For scheduled work use `--future` to read the separate Future list. Check the actual dates before describing an entry as upcoming. Some Future entries have past start and end dates.

Combine `--type planned` or `--type unplanned` with `--label` for part of a map label or `--incident` for an exact incident ID. Text matching ignores case, accents, quote styles and dash variants. The published ID takes priority. If several IDs match a spelling variant, use the exact ID from the list. No filters returns all Current entries including incidents missing map labels.

- Report the incident ID, type, customer count, published reason, update and estimates with any warnings. Timestamps have NSW offsets and retrieval uses UTC. Some incidents have an elapsed end time or estimate while still listed. Never infer supply, safety or confirmed restoration.
- Labels identify approximate markers. A marker can represent multiple localities. Some incidents have no points or no matching map label. Give the missing count. A failed search cannot establish that an area has power. No property lookup or cancelled or completed feeds.
- JSON `results` contains listings and `meta` contains the source links, newest incident update (`latest_data`), retrieval time, total, matches and label coverage. The feed has no separate issue time. Null means unknown.
- Report any `meta.skipped` count and `meta.skipped_records` names. Results may be incomplete. A miss with skipped records or a potentially matching unlabelled incident exits 6.
- Exit 2 indicates a confirmed filter miss or invalid input, 3 missing time zone, 4 blocked, 5 network failure and 6 unverifiable data. The website can refuse cloud connections. A home connection may work.

© Essential Energy. Include the [map](https://www.essentialenergy.com.au/outages-and-faults/power-outages) and outage number 13 20 80. The [outage disclaimer](https://www.essentialenergy.com.au/outages-and-faults/outage-disclaimer) limits the information to general purposes and disclaims guarantees of accuracy and completeness. No open licence found. Check permission for redistribution or commercial use. For integration use the provider's data-access process. See [source notes](references/source-notes.md).
