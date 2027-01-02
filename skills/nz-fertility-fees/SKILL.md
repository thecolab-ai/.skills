---
name: nz-fertility-fees
description: "Look up Fertility Associates New Zealand fees for consultations, fertility tests, IVF stages, non-IVF treatments such as IUI and frozen storage. Includes published NZD charges, exclusions and refunds. No personalised total, treatment advice or funding eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Fertility Associates"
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
  thecolab.source_url: "https://www.fertilityassociates.co.nz/treatment-costs-and-payment-options"
  thecolab.allowed_domains: "www.fertilityassociates.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fertility Associates NZ fee tables

Read the [published treatment costs](https://www.fertilityassociates.co.nz/treatment-costs-and-payment-options)
from this directory. Choose one group.

    python3 scripts/cli.py consultations
    python3 scripts/cli.py tests --json
    python3 scripts/cli.py ivf --json
    python3 scripts/cli.py non-ivf --json
    python3 scripts/cli.py storage --json

- Report NZD including GST, the linked source section and UTC retrieval
  time. The effective date is unknown. Prices can change without notice.
- Read rows in order. Keep the table, stage or test group, heading,
  original cells and conditions together. A blank cell has no stated
  amount. Preserve ranges, estimates, “from”, “ask at clinic”, package
  units, exclusions and refund conditions. Non-IVF tables separate
  cycle charges from estimated medication costs.
- Report returned and total rows including headings and terms. If
  partial, name skipped rows and flag the gaps. Never total stages,
  apply a refund, predict outcomes or infer what someone will pay.
- For storage, keep sperm, eggs and embryos separate from ovarian tissue.
  Preserve the stated billing period and prepaid restrictions, including
  the footnote in `meta.conditions`.
- Covers consultations, pre-treatment tests, three IVF stages,
  non-IVF treatments and frozen storage. Excludes separate donor, shipping,
  international, fertility cover and other later sections. No clinical
  guidance, funding decisions, payments or appointments.

The page credits Fertility Associates. Its [terms](https://www.fertilityassociates.co.nz/terms-conditions)
cover services and payment. No open data licence or commercial reuse
permission identified. MIT covers the code. See [source notes](references/source-notes.md).
