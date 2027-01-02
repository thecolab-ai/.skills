---
name: au-outback-prices
description: "Check the Australian Low-cost Essentials Subsidy Scheme intended maximum price list linked by Outback Stores. Look up a product or barcode, GST-inclusive AUD amount, effective date and reference date. No proof of local shelf prices, stock or eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Outback Stores Pty Ltd"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://outbackstores.com.au/"
  thecolab.allowed_domains: "outbackstores.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Outback Stores intended maximum prices

Use from this directory with Python 3.10+ and Australia/Darwin time zone
data. The site timed out on a cloud connection. Use a home connection.
Supply part of the description or category, or an exact 13-digit barcode.

```bash
python3 scripts/cli.py "uht milk" --json
python3 scripts/cli.py 9300633332822
```

- Quote each description, size and barcode with the **intended maximum
  price** in AUD including GST. The list references a corporate average.
  Actual local shelf prices, stock, participation and eligibility are unknown.
  Never infer what someone paid, or a breach of scheme rules.
- Include the linked PDF, effective date, corporate average reference date
  and UTC retrieval time. The dates are calendar dates. Use Darwin time
  for the month boundary. The sheet must start on the first of the month.
  The menu may link next month’s sheet up to seven days early or
  still link an earlier sheet. Quote the warning when
  `meta.list_period` is `upcoming` or `previous`. Only `current` is for
  this month.
- This covers the navigation menu's Product List only. The separate fruit
  and vegetables flyer is outside scope. Total counts all barcode rows in
  the sheet. No match, broken downloads, inconsistent dates, scans and changed layouts
  give errors.

© Outback Stores. The [site](https://outbackstores.com.au/) carries a
copyright notice. No open licence or commercial reuse grant for the PDF
was found. Check rights with the publisher before redistribution.
See [source notes](references/source-notes.md).
