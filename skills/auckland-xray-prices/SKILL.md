---
name: auckland-xray-prices
description: "Look up Auckland X-Ray & Imaging Services (New Zealand) indicative scan prices, including CT, pregnancy ultrasound, X-ray, cardiac imaging and ACC or private injection fees. No quotes, eligibility or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "health"
  thecolab.source_owner: "Auckland X-Ray & Imaging Services Limited"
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
  thecolab.source_url: "https://aucklandxray.co.nz/transparent-pricing/"
  thecolab.allowed_domains: "aucklandxray.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland X-Ray prices

Read one [public price list](https://aucklandxray.co.nz/transparent-pricing/) for the Mt Eden provider. Run here with Python 3.10+ and internet access.

```bash
python3 scripts/cli.py --item chest
python3 scripts/cli.py --section CT --item head --json
python3 scripts/cli.py --section Pregnancy --item twins --json
python3 scripts/cli.py --section "Ultrasound-guided injections" --item bursal
```

Omit both filters to list all visible rows. Section matches a whole heading and item matches a literal substring. Both ignore case, accents, quotes and dash styles. CT and CT Scan also match CT Scans. Xray also matches X-Ray. An ACC substring also matches non-ACC labels. Keep the full label, section and fee conditions with every price. An unknown price is null. Never calculate discounts, apply a surcharge, infer coverage or promise availability.

Report the source link, UTC retrieval time, source month and indicative NZD including GST. Keep the provider’s published age and voucher conditions from `meta.notice` with relevant prices. The provider confirms final prices. Report partial coverage whenever flagged, including skipped rows, unknown amounts, conflicting prices for the same section and item (`conflicting_rows`) and conflicts between the title count and the visible list. A search miss covers visible rows only. A complete page fetch does not establish a complete price schedule.

[Terms, sections 3 and 5](https://aucklandxray.co.nz/terms-conditions/) say prices are indicative and prohibit reproducing or distributing website content without written consent. Use only as permitted. MIT applies to the code. See [source notes](references/source-notes.md).
