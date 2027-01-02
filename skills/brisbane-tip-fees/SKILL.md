---
name: brisbane-tip-fees
description: "Check Brisbane City Council tip fees for domestic and commercial waste in Queensland, Australia. Returns resource recovery centre prices by vehicle and load, green waste, mattress and polystyrene fees, voucher restrictions and separate DAIA member rates. No quotes."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://www.brisbane.qld.gov.au/bins-waste-and-recycling/waste-and-recycling-facilities/resource-recovery-centres"
  thecolab.allowed_domains: "www.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane resource recovery centre fees

Use Python 3.10+ and network access. Run from this folder.

```sh
python3 scripts/cli.py --stream domestic
python3 scripts/cli.py --stream commercial --json
python3 scripts/cli.py --stream daia --json
```

Choose the standard domestic or commercial schedule or use `daia` for
Demolition and Asbestos Industry Association (Qld) members. The member
schedule covers uncontaminated green waste only and excludes vouchers.
Keep the vehicle,
waste type, weight band and price together. Retain both parts of the
polystyrene charge. A null weight means the source leaves that cell
blank. Fees are assumed AUD. Do not calculate totals, resolve overlapping
weight boundaries, or infer charges beyond listed bands.

Include vehicle restrictions and report the voucher notes with their
conditions. Do not infer voucher eligibility. Free
recycling, opening times and waste acceptance rules are outside scope.
Report expected and returned fee counts and any partial coverage.
Use the [Council page](https://www.brisbane.qld.gov.au/bins-waste-and-recycling/waste-and-recycling-facilities/resource-recovery-centres)
for confirmation. Cite each table revision and UTC retrieval time.
`latest_data` is the latest returned table revision. Effective dates
are unknown.

© Brisbane City Council 2016. Extracted and reformatted under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[Council terms](https://www.brisbane.qld.gov.au/about-council/governance-and-strategy/privacy-and-legal)
exclude branding, insignia, trademarks, third-party and otherwise
marked material. See [source notes](references/source-notes.md).
