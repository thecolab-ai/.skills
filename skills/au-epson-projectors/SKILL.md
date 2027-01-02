---
name: au-epson-projectors
description: "Read Epson Australia home projector prices including GST, stock labels and published features by model or product code. Distinguishes screen bundles and projector-only listings. No retailer inventory, purchases or recommendations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Epson Australia"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.epson.com.au/products/projectors-for-home/"
  thecolab.allowed_domains: "www.epson.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Epson Australia home projectors

Read the model cards in [Epson's home range](https://www.epson.com.au/products/projectors-for-home/).
Omit the identifier for the full listing or pass an exact model ID or
product code. Matching ignores case, accents and quotes, and treats dashes
like spaces. A projector with a screen has its own ID.

```bash
python3 skills/au-epson-projectors/scripts/cli.py --json
python3 skills/au-epson-projectors/scripts/cli.py EH-LS670B
python3 skills/au-epson-projectors/scripts/cli.py LS670B_U120ALR --json
```

- Report the full title and model ID, AUD price including GST, stock
  label and link. Keep feature wording and units. Do not equate 4K
  branding with native resolution or infer a price from a related model.
- A blank price or stock field means unknown. A named retailer is a
  message only. No dealer availability, delivery checks or orders.
- Give the source and UTC retrieval time. No publication or price date
  is supplied. The listing fits on one page. Report returned versus
  total verified models and total_cards before grouping. If partial,
  report `skipped_cards` by position with the corresponding `skipped_names`,
  including conflicting repeats.
- Empty labelled carousels give partial results, even if all are empty.
  Report the categories from the note. Availability remains unknown.
  An unreadable page or a missed model in a partial catalogue exits 6.
  An unknown model in a complete catalogue exits
  2, an access block 4 and a network failure 5. See [source notes](references/source-notes.md).

© Epson Australia Pty Ltd. All rights reserved. The [terms of use](https://www.epson.com.au/company/other/terms-of-use.asp)
permit downloading to a single stand-alone computer for personal,
non-commercial use. Keep proprietary notices. Commercial exploitation,
reproduction or distribution requires prior written consent.
