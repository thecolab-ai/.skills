---
name: nz-haka-house
description: "Read New Zealand Haka House hostel FAQs for check-in, checkout, reception hours, late arrivals, luggage storage and parking at 13 locations. Personal use only. No reservations, room rates or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,auckland,waikato,bay-of-plenty,wellington,canterbury,west-coast,otago"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Haka House"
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
  thecolab.source_url: "https://hakahouse.com/faq/"
  thecolab.allowed_domains: "hakahouse.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Haka House hostel arrival FAQs

For personal use, retrieve the five arrival and parking answers from one Haka House property page. See the [group FAQ](https://hakahouse.com/faq/) for general policies.

```sh
python3 scripts/cli.py lake-tekapo
python3 scripts/cli.py wellington --json
```

Choose the exact hostel.

- North Island choices are `auckland-city`, `auckland-kroad`, `bay-of-islands`, `rotorua`, `taupo` and `wellington`.
- South Island choices are `aoraki-mt-cook`, `christchurch`, `lake-tekapo`, `franz-josef`, `queenstown-lakefront`, `queenstown` and `wanaka`. The [Lakefront hostel](https://hakahouse.com/queenstown-lakefront/) links to the Lakeside FAQ.

Keep the check-in and checkout, reception, late arrival, luggage storage and parking answers intact. Preserve ambiguous times such as Wellington's mixed clock notation. Local times are assumed Pacific/Auckland. A 24-hour reception answer may sit alongside separate late arrival conditions. The page modification time does not establish whether today's arrangements, parking spaces or beds are available. No booking or contact requests. JSON includes the FAQ link, modification time, UTC retrieval, coverage and answer count. No paging.

© Haka House and identified contributors. Under the [website terms](https://hakahouse.com/terms-conditions/) only unmodified personal extracts with ownership acknowledged are covered by the personal-use exception. Keep graphics with their accompanying text. Third-party transfers and other copying require prior written permission. Commercial use requires a licence.

See [source notes](references/source-notes.md). JSON uses `scripts/provenance.py`. Check with `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
