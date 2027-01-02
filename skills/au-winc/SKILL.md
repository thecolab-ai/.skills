---
name: au-winc
description: "Check a Winc Australia office product link for brand, pack size, manufacturer code, specifications, listed compatible models and the public stock count before postcode selection. No prices or local availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Winc Australia"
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
  thecolab.source_url: "https://www.winc.com.au/"
  thecolab.allowed_domains: "www.winc.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Winc Australia product details

Use a [Winc](https://www.winc.com.au/) product link without query parameters,
or the slug and eight-digit code after /main-catalogue-productdetail/.
A trailing slash is optional. A bare code is insufficient. One product per request, no search or paging.

```bash
python3 skills/au-winc/scripts/cli.py https://www.winc.com.au/main-catalogue-productdetail/dymo-d1-label-printer-tape-12mm-x-7m-black-on-white/86548040 --json
python3 skills/au-winc/scripts/cli.py winc-laminating-pouches-a4-80-micron-gloss-pack-100/86713671
python3 skills/au-winc/scripts/cli.py avery-sheet-protector-a4-heavy-duty-200-micron-clear-pack-10/86582034
```

Quote the public sales unit and stock label separately. Winc does not say
whether the count is packs or individual pieces, where they are, or when
it last refreshed. No login, price, local stock, delivery estimate or order.
Keep units as displayed and distinguish the Winc product code from the
manufacturer code. Report only explicitly listed compatible models. A missing
list means unknown and a missing model does not establish incompatibility.

JSON results contain the available specification rows, sometimes only Codes.
An empty stock area, withdrawn text or an unverified stock label means
unknown (null in JSON), never zero.
Report partial results with the skipped count and row labels. Codes must
still verify. Quote `brand` separately from the title when present.
Meta includes the readable specification row total, product
code, title, sales unit, guest stock label, compatible models or null, source
link and UTC retrieval time. No source timestamp. Exit 2 for invalid links
or 404, 4 blocked or limited, 5 network failure, 6 changed or incomplete page.
This site can refuse cloud servers (429). Run it from a home connection.

[Winc terms](https://www.winc.com.au/page/term) cover sales including
backorders and pricing errors. No open licence identified. [robots.txt](https://www.winc.com.au/robots.txt)
disallows automated access to this path for some agents. Check that your
use is allowed. See [source notes](references/source-notes.md).
