---
name: au-ultimate-gift-cards
description: "Look up Australian Ultimate Gift Cards retailers by brand, card or shopping method. See in-store, online and eGift exchange listings. No balance checks, card details, exchanges or payment guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Blackhawk Network (Australia) Pty Ltd"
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
  thecolab.source_url: "https://www.ultimategiftcards.com.au/all-retailers/"
  thecolab.allowed_domains: "www.ultimategiftcards.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Ultimate Gift Cards retailers

Read the public [participating retailers](https://www.ultimategiftcards.com.au/all-retailers/)
directory. Use public names only. Never request or enter a card number, PIN
or other payment details. This skill cannot check balances, exchange a card
or verify whether a transaction will work.

```bash
python3 scripts/cli.py --retailer 'JB Hi-Fi' --json
python3 scripts/cli.py --card Kids --method exchange
python3 scripts/cli.py --retailer "Ella Bache" --card Her
```

- Supply at least one filter. Retailer is a case-insensitive substring. Card
  matches a whole public name. Both filters ignore case, accents, quotes and dash spacing. See `meta.card_names` for choices.
  Keep similarly named cards such as Thanks and Thank You distinct.
- Method is `online`, `in-store` or `exchange`. Exchange means exchanging for
  a merchant eGift. Never report that alone as direct in-store or online use.
- Filters combine on a retailer. Return the full listed methods, card names
  and any `restriction` for each match. These are separate retailer labels.
  The page does not verify each combination, specific branches or older cards.
- `meta.total` counts all merchants on one page before filtering. Cite its URL,
  `latest_data` (page modification only) and `retrieved_at` (UTC). No individual
  listing update date. No match means acceptance is unknown.
- Exit 2 for invalid or unmatched filters, 4 for blocks, 5 for unavailable
  service and 6 for incomplete or inconsistent pages.

Blackhawk Network's [terms](https://www.ultimategiftcards.com.au/terms-conditions/)
say participating merchants and functionality can change. Exchanged eGifts
have their own terms and expiry. The footer reserves all rights. No open or
commercial reuse licence identified. See [source notes](references/source-notes.md).
