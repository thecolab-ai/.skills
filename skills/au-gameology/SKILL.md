---
name: au-gameology
description: "Find Australian board games at Gameology and check player counts, play time, age labels, AUD price and pre-order wording for a single edition. No stock guarantee or game recommendations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "Gameology"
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
  thecolab.source_url: "https://www.gameology.com.au/"
  thecolab.allowed_domains: "www.gameology.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gameology Australia

For personal, non-commercial lookups of board game editions on the
[Australian shop](https://www.gameology.com.au/), run from this directory.

```sh
python3 scripts/cli.py search wingspan
python3 scripts/cli.py game wingspan-pocket --json
python3 scripts/cli.py game fantasy-realms-egyptian-legends --json
python3 scripts/cli.py game catan-6th-edition-base-game --json
```

Search returns up to five shop suggestions. Keep the title, category and
handle. Suggestions can include expansions, accessories and unrelated
products. No full count, date or next page is available. An empty response
does not rule out a product.
Search folds accents, removes quotes and treats dashes as spaces. Use
`search "Baldur’s Gate" --literal` to send the original spelling and
punctuation. The shop can return different suggestions. Report
skipped_count and skipped when a suggestion could not be verified. The
optional price_min and price_max come from suggestions without currency
labels. Confirm AUD prices with `game`.

Pass the handle of a single-variant Board Games listing to `game`. Report
the SKU if supplied, AUD price, age and player labels, play time and unit exactly as shown.
Some play times omit units. Leave blanks unknown. Preserve the release
label and purchase button together. Gameology can mark pre-orders as
available in its product feeds. Neither the button nor the release estimate
confirms stock, arrival or pickup. No purchase, account or reservation.

`latest_data` is null for product details. The feed timestamp can follow
request time. Product and price update dates are unknown.
Retrieval is UTC. Exit 2 covers invalid, missing or unsupported products,
4 refusal or rate limits, 5 network failure and 6 changed or
inconsistent data.

[Gameology terms](https://www.gameology.com.au/pages/terms-of-use) limit
content to personal use, prohibit republication, copying and commercial
exploitation, and restrict linking and automated purchasing. No endorsement
is implied. Do not redistribute results. See [source notes](references/source-notes.md).
