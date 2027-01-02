---
name: nelson-tasman-bus-fares
description: "Look up Nelson and Tasman eBus fares in New Zealand on routes 1 to 6. Returns Bee Card and cash prices by zone count, passenger labels, transfer rules and published zone descriptions. No Late Late Bus pricing, trip calculations, timetable or eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "nelson,tasman"
  thecolab.category: "transport"
  thecolab.source_owner: "eBus Nelson Tasman"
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
  thecolab.source_url: "https://ebus.nz/using-ebus/fares-and-zones/"
  thecolab.allowed_domains: "ebus.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nelson Tasman Bus Fares

Use `scripts/cli.py` only for bounded public read-only pages. Do not add account,
cart, checkout, booking, or payment flows. Read `references/source-notes.md` and
verify parsers with fixtures before running `scripts/smoke_test.py`.

Return data with the provenance envelope from `scripts/provenance.py`: source
URL, publisher, retrieval time, known data licence and source-stated latest data.
See `references/source-notes.md` for errors and optional spatial output.
Read the Nelson and Tasman councils' [eBus fares and zones](https://ebus.nz/using-ebus/fares-and-zones/)
for routes 1–6. Supply the number of zones travelled, from 1 to 3.

```bash
python3 scripts/cli.py --zones 1
python3 scripts/cli.py --zones 3 --json
```

- Keep the payment method and passenger label with each NZD fare. Preserve
  the off-peak qualification on SuperGold. Report the cash proof-of-age
  note alongside the child cash label. The source uses different age wording
  in these places. Do not resolve eligibility.
- `meta.areas` lists the three named geographic zones and route descriptions.
  Zone number and number of zones travelled have different meanings. There
  is no origin-to-destination calculation.
- Report `meta.transfers`, distinguishing Bee Card rules from cash ticket
  conditions. Times are local to Pacific/Auckland. The site gives no effective
  date for the table. Include the link, UTC retrieval time and unknown validity.
- The [November 2026 notice](https://ebus.nz/news/ebus-to-run-until-11pm-on-friday-and-saturday-nights/)
  says a new evening service replaces the Late Late Bus. Exclude its separate
  old price even though it remains on the fare page.
- JSON totals count payment and passenger rows after expanding merged cells.
  The page is unpaged. Invalid zone counts exit 2, access blocks or limits
  exit 4, network failures 5 and changed or incomplete tables 6.

The [conditions of carriage](https://ebus.nz/using-ebus/conditions-of-carriage/)
cover passenger travel. No open licence for the website data was found.
Credit eBus and link to the source. See [source notes](references/source-notes.md).
