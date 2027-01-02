---
name: nz-voyager-broadband
description: "Look up New Zealand Voyager home broadband prices, fibre and Hyperfibre speed options, ADSL/VDSL, setup and contract terms. No address availability, business plans or checkout quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Voyager Internet Ltd"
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
  thecolab.source_url: "https://voyager.nz/home"
  thecolab.allowed_domains: "voyager.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Voyager home broadband

Read [home offers](https://voyager.nz/home) and
[Hyperfibre details](https://voyager.nz/home/hyperfibre).

```bash
python3 scripts/cli.py
python3 scripts/cli.py --service fibre --json
python3 scripts/cli.py --service hyperfibre --json
```

- Optionally select `fibre`, `hyperfibre` or `dsl`. Counts are listings.
  Unlimited Fibre groups two speed options at a **starting** price.
  Individual tier prices in that group are unknown. Keep ADSL/VDSL together.
- Give advertised NZD/month with any “from” qualifier, price change notice
  and NZ effective date, setup wording, contract options and speeds in Mbps.
  Speeds are advertised limits. Availability, actual throughput, extra
  equipment and nonstandard installation costs are unknown.
- State the fair use, router and early termination caveats, both page URLs
  and UTC retrieval time. The listings have no publication date.
- © Voyager Internet Ltd. [Consumer terms](https://voyager.nz/terms/home)
  section 19 includes NZ GST unless otherwise stated.
  [Broadband terms](https://voyager.nz/terms/home/consumer-broadband-service-terms)
  apply. No open licence or commercial reuse grant identified. Check
  permission before reuse. See [source notes](references/source-notes.md).
