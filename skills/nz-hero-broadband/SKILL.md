---
name: nz-hero-broadband
description: "Check New Zealand Hero Internet residential broadband plans, monthly NZD prices with and without GST, data caps, speeds and installation fees for fibre, 4G fixed wireless and DSL. No business-only plans, coverage check or signup."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Hero Internet Ltd"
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
  thecolab.source_url: "https://www.hero.co.nz/unlimited-broadband.html"
  thecolab.allowed_domains: "www.hero.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hero Internet home broadband

Read the [NZ broadband cards and terms](https://www.hero.co.nz/unlimited-broadband.html).

```bash
python3 skills/nz-hero-broadband/scripts/cli.py
python3 skills/nz-hero-broadband/scripts/cli.py --service fibre --json
```

Omit the service to see every residential option or select `fibre`, `4g`
or `dsl`. Names like `4G`, `fixed wireless`, `VDSL` and `ADSL` work too. Shared business and residential cards are included.

- Report partial results, the count and names of skipped plans, even when
  filtering. The total includes all residential cards. An unreadable set
  of requested plans or unverifiable shared terms gives an error.
- Quote the monthly NZD price with its GST label. Prices with and without
  GST are read separately. Include the setup fee, coverage and modem terms
  alongside the speed and data allowance. For 4G, give the compatible BYO
  models and quote Hero’s optional modem separately from installation.
- Preserve the card's data cap. The Full Speed 4G card lists a cap despite
  a general unlimited-data claim. Its reset period is unknown.
- Use `meta.ip_terms` to distinguish included public IPv4 from the extra
  static address charge. Check `trial_terms` per plan. Missing details are unknown.
- Speeds are advertised. Fibre terms mention other speed tiers and regional
  pricing. Keep those notes separate from card rates. Tail extensions may cost extra. Confirm details with Hero before
  relying on a price for an address. No availability checks.
- No effective dates are shown. Leave `latest_data` unknown and cite the
  page URL and UTC retrieval timestamp.

© Hero Internet Ltd. All rights reserved. [Service terms](https://www.hero.co.nz/terms.html)
apply. No open licence or commercial reuse rights identified.
See [source notes](references/source-notes.md).

Run `scripts/test_contract.py` with Python for offline checks or
`scripts/smoke_test.py` for fixtures and a live request.
