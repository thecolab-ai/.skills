---
name: nz-mt-hutt-season-passes
description: "Compare New Zealand Mt Hutt and 3 Peak ski season pass price tables by age group, sale period and First Tracks add-on. Includes Coronet Peak and The Remarkables on 3 Peak. No checkout or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "methven"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "NZSki"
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
  thecolab.source_url: "https://www.mthutt.co.nz/shop-all/mt-hutt-season-pass"
  thecolab.allowed_domains: "www.mthutt.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mt Hutt and 3 Peak season pass tables

Read either [Mt Hutt only](https://www.mthutt.co.nz/shop-all/mt-hutt-season-pass) or [3 Peak](https://www.mthutt.co.nz/shop-all/3-peak-pass) covering Mt Hutt, Coronet Peak and The Remarkables.

```sh
python3 scripts/cli.py mt-hutt
python3 scripts/cli.py 3-peak --json
```

- Report the adult, child, senior and student table rows with the printed sale labels and tooltip dates. The site hides the unpriced Junior rows. No age or renewal eligibility decisions. Keep student requirements attached.
- Use the product's own age wording, First Tracks hours, blackout and night ski notes when present. Only give a season year when explicitly listed. Keep the two products separate. A missing note leaves that detail unknown.
- The product argument also accepts quoted names such as "3 Peak". JSON keeps `partial` true for the limited table scope. Report any `skipped_count` and the group, row and tier in `skipped`. The offer count excludes unreadable rows.
- Dollar amounts are per pass with NZD assumed. First Tracks is a separate add-on. The tables include expired, future and possibly overlapping sale periods. At verification the 3 Peak Earlybird tooltip started in November 2025 alongside offers ending October 2026. Preserve dates as printed including missing years. Assume Pacific/Auckland time.
- JSON includes the product, access wording, source URL, number of offers, UTC retrieval and website publication timestamp. The price update date and active offer are unknown. No checkout, booking, savings calculation, Ikon bundles or unrelated offers. One unpaged table per request.

© NZSki. Under [operator terms](https://www.nzski.com/terms-conditions) commercial pass use requires prior approval. No open licence or commercial reuse grant for the pricing data identified.

See [source notes](references/source-notes.md). JSON uses `scripts/provenance.py`. Check with `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
