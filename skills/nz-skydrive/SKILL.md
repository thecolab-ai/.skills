---
name: nz-skydrive
description: "Read New Zealand SkyDrive airport shuttle FAQs for Auckland and Queenstown–Wānaka. Look up terminal stops, first and last services, journey times, baggage and pet limits, discounts, ticket changes and refunds. No live schedules, fare quotes or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,otago"
  thecolab.category: "transport"
  thecolab.source_owner: "SkyDrive (Ritchies)"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.skydrive.co.nz/help/"
  thecolab.allowed_domains: "www.skydrive.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SkyDrive airport shuttles

Read one section of the [operator FAQ](https://www.skydrive.co.nz/help/).
Keep requests at least 10 seconds apart in line with the site's crawl delay.
Run either example with or without `--json`.

```bash
python3 skills/nz-skydrive/scripts/cli.py stops
python3 skills/nz-skydrive/scripts/cli.py luggage --json
```

| Topic | Published answers |
|---|---|
| stops | Airport bus stops, operating days, first and last services, journey times |
| luggage | Checked bags, bikes, dogs, strollers, prohibited items |
| tickets | Ticket purchase and validity |
| changes | Missed shuttles, changes, cancellations and refunds |
| fares | Discounts and fare conditions |
| travel | Carriage rules, food and pets |
| lost | Lost property procedure |
| popular | Common questions including delayed flights |

- Quote only the relevant operator information. Keep Auckland and Central
  Otago conditions separate. A last arrival is not a departure. Retain the
  source's wording on times and any capacity conditions. Times are local to
  Pacific/Auckland (NZST or NZDT).
- `meta.total` counts answers in the selected section of one unpaginated
  page. `latest_data` is the overall page modification with its UTC offset.
  Retrieval is UTC. Individual answers are undated. No live confirmation
  of prices, availability or running status is available.
- © SkyDrive, part of Ritchies. The site links its
  [Privacy & Data policy](https://www.skydrive.co.nz/privacy-data/).
  No open reuse licence was identified. Link to the FAQ for forms and
  contact links. See `references/source-notes.md` for parsing limits.
