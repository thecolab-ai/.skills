---
name: nz-provisional-tax-dates
description: "Fetch New Zealand IRD provisional tax instalment dates for a standard 31 March balance date. Covers ratio, standard or estimation, and both AIM filing schedules. Published day and month only, without holiday adjustments, personalised deadlines or tax calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.source_url: "https://www.ird.govt.nz/income-tax/provisional-tax/paying-your-provisional-tax/payment-dates-for-provisional-tax"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Provisional tax instalments

Use the [Inland Revenue payment tables](https://www.ird.govt.nz/income-tax/provisional-tax/paying-your-provisional-tax/payment-dates-for-provisional-tax)
only for a **31 March balance date**. Give the option and conditions
alongside the instalments. Report the listed NZ day and month in order.
These recurring tables provide no year, weekend or public holiday
adjustment, or taxpayer-specific deadline. Do not infer the next payment.

```bash
python3 skills/nz-provisional-tax-dates/scripts/cli.py
python3 skills/nz-provisional-tax-dates/scripts/cli.py --schedule aim-monthly --json
```

Omit `--schedule` for all four tables. Use `--json` for machine output.

| Schedule | IRD table |
| --- | --- |
| `ratio` | Ratio option |
| `standard-estimation` | General standard or estimation schedule. GST registration may allow other options. |
| `aim-monthly` | Accounting income method with monthly GST returns |
| `aim-two-monthly` | AIM with two- or six-monthly GST returns, or no GST registration |

`meta.latest_data` is the page update, not a due date. Dates use
Pacific/Auckland and retrieval time is UTC. The page has no pagination.
`total` and `returned` count schedules. See [source notes](references/source-notes.md).

Output and fixture adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit misleading or derogatory use.
Branding, images and third-party material are excluded.
