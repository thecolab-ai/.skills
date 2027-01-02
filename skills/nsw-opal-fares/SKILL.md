---
name: nsw-opal-fares
description: "Look up public transport fares and caps on the New South Wales Opal network by passenger and mode. Includes Newcastle Stockton ferry, light rail, bus and train distance bands. Personal trip planning only. No trip costing, timetable, single tickets or eligibility checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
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
  thecolab.source_url: "https://transportnsw.info/tickets-fares/fares/adult-opal-fares"
  thecolab.allowed_domains: "transportnsw.info"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Opal fares

Use this for **personal trip planning only**. Transport for NSW retains copyright. Its [website terms](https://transportnsw.info/about-us/terms-conditions-of-using-this-site) limit website use to personal trip planning, uses allowed by law or separate written agreement. Commercial use and copying are prohibited. No Creative Commons licence applies.

```bash
python3 skills/nsw-opal-fares/scripts/cli.py adult --mode ferry
python3 skills/nsw-opal-fares/scripts/cli.py child --mode light-rail --json
python3 skills/nsw-opal-fares/scripts/cli.py concession --mode bus --json
python3 skills/nsw-opal-fares/scripts/cli.py gold --json
```

Choose `adult`, `child` (Child/Youth), `concession` or `gold` (Senior/Pensioner). Omit `--mode` for every table on that page. Use `train` for both metro and train. Covers the NSW Opal network including Newcastle, the Central Coast and Wollongong. Excludes regional fares outside Opal.

- Quote the band or service name and its printed fare headings together in AUD. Keep the Newcastle Stockton ferry exception separate from general ferry bands. Some off-peak values appear in parentheses. Gold fares may reflect the daily cap.
- Include `meta.caps_and_conditions`, the additional Sydney Airport train station access fee caveat and the private ferry exclusion. OpalPay has separate terms. No personal entitlement, time classification, trip distance, transfer, single ticket or fare calculation. Do not apply a discount to an already discounted fare.
- Give the source URL and UTC retrieval time. The pages give no verified effective date or update date. Use NSW local days (Australia/Sydney). `meta.total` and `returned` count rows before and after the mode filter. `paging_complete` covers the one passenger page.
- Exit 2 indicates invalid input, 4 blocked, 5 network failure and 6 unverifiable data. See [source notes](references/source-notes.md).
