---
name: nelson-marlborough-airport-parking
description: "Look up airport parking prices for Nelson and Marlborough (Blenheim, Woodbourne), New Zealand. Compare published short and long stay rate bands, free minutes and caps. Excludes advance booking quotes, availability and trip cost calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "nelson,marlborough"
  thecolab.category: "transport"
  thecolab.source_owner: "Nelson Airport and Marlborough Airport Limited"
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
  thecolab.source_url: "https://www.nelsonairport.co.nz/parking-and-transport/parking/"
  thecolab.allowed_domains: "www.nelsonairport.co.nz,www.marlboroughairport.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nelson and Marlborough airport parking

From the skill folder, select one airport per request. Use `--json` on either command for structured output.

```bash
python3 scripts/cli.py nelson --json
python3 scripts/cli.py marlborough
```

- Report the car park, duration wording and NZD rate together. Keep “per day”, part periods and caps intact. Local time is Pacific/Auckland.
- [Nelson](https://www.nelsonairport.co.nz/parking-and-transport/parking/) has separate Main and Long Stay tables. Long Stay has no hourly rate. [Marlborough](https://www.marlboroughairport.co.nz/transport/parking) lists Short-term and Long-term rates side by side, including weekly caps.
- Quote the source URL and UTC retrieval time. Both tariff dates and freshness are unknown. Each response covers every public rate cell in those tables. Excludes forecourt drop-off rules, discounts, online quotes, vacancies and calculated totals.
- Marlborough refuses some cloud servers. Run it from a home connection with at least seven seconds between requests.

© Nelson Airport. Its [parking conditions](https://www.nelsonairport.co.nz/about/corporate-documents/terms-and-conditions/terms-and-conditions/) govern car park use. No open licence found. © Marlborough Airport Limited. Its [website terms](https://www.marlboroughairport.co.nz/terms-and-conditions) allow reproduction for website tasks or personal non-commercial use. Acknowledge copyright, reproduce accurately without misleading, and exclude third-party rights.

See [source notes](references/source-notes.md).
