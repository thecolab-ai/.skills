---
name: manawatu-whanganui-bus-fares
description: "Compare the dated Connect bus fares and weekly caps for one to four zones in Manawatū-Whanganui, New Zealand including Palmerston North and Whanganui. Includes Bee Card, cash, concessions and SuperGold conditions. No route pricing, zone mapping or eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "manawatu-whanganui"
  thecolab.place: "whanganui"
  thecolab.category: "transport"
  thecolab.source_owner: "Horizons Regional Council"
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
  thecolab.source_url: "https://www.goconnect.org.nz/fares/fare-information"
  thecolab.allowed_domains: "www.goconnect.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Manawatu Whanganui Bus Fares

Use `scripts/cli.py` only for bounded public read-only pages. Do not add account,
cart, checkout, booking, or payment flows. Read `references/source-notes.md` and
verify parsers with fixtures before running `scripts/smoke_test.py`.

Return data with the provenance envelope from `scripts/provenance.py`: source
URL, publisher, retrieval time, known data licence and source-stated latest data.
See `references/source-notes.md` for errors and optional spatial output.
Use the [Horizons Connect fare tables](https://www.goconnect.org.nz/fares/fare-information)
for one zone count from 1 to 4. The user supplies the count. No route or
journey calculation is available.

```bash
python3 scripts/cli.py --zones 1
python3 scripts/cli.py --zones 2 --json
```

- Report each table with its effective date and the UTC retrieval time.
  The later tariff may still be in the future. The standalone Adult Fare Cap
  table has no effective date. `meta.latest_data` is the latest **effective**
  date printed here. The page update date and present validity are unknown.
- Prices and maximum weekly spends are NZD. Trips Before Fare Cap is a
  trip count. Preserve the printed amounts even when rounded differently
  across tables. Keep the SuperGold time restrictions and registered Bee Card
  cap conditions with the prices. Times are local to Pacific/Auckland.
- This is the general tariff. Service-specific exceptions and tertiary
  arrangements may apply. No eligibility or best-price decisions.
- JSON totals count the four tables on the page. Errors return no rows.
  Exit 2 indicates bad input, 4 blocked or rate limited, 5 network failure
  and 6 changed or incomplete fare information.

© Horizons Regional Council. [Website terms](https://www.goconnect.org.nz/terms-and-conditions)
permit personal and business use. Copying or republishing a substantial
amount requires prior written consent. Use in legal disputes is prohibited.
Share only the requested facts with attribution and a link.
See [source notes](references/source-notes.md).
