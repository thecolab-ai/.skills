---
name: au-festool-promotions
description: "Look up Festool Australia redemption listings by tool name or item number, campaign bonuses by tool family, prices including GST, backorder labels, purchase dates and both published claim timing rules. No stock, eligibility or deadline calculation."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Festool Australia"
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
  thecolab.source_url: "https://www.festool.com.au/promotions/redemptions.html"
  thecolab.allowed_domains: "www.festool.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Festool Australia redemption listings

Read the [redemption grid](https://www.festool.com.au/promotions/redemptions.html)
and the [general promotion terms](https://www.festool.com.au/festool-australia-promotion-terms-conditions).
List the full grid, enter a six-digit item number or use `--find` with
part of a tool name. Name matching ignores case, accents and quotes
and treats dashes like spaces.

```bash
python3 scripts/cli.py
python3 scripts/cli.py 576882
python3 scripts/cli.py 578297 --json
python3 scripts/cli.py --find "DSC-AGC" --json
```

- Report the tool name, item number, product link and AUD price including
  GST. Keep the static button label. Even “Add to Cart” gives no stock
  guarantee. No checkout, dealer availability or bonus assignment.
- `meta.campaign_offers` lists the published families and bonus values for
  the whole campaign, even on a filtered lookup. Keep `offer_conditions`
  with these values. They are separate from tool prices. A missing list
  means the bonus details are unknown.
- Cite **both** timing rules with their URLs. The offer counts days from
  purchase and requires warranty registration first and an invoice.
  The general terms count days from campaign end and include exclusions
  such as dealers, resellers and commercial entities. Neither a final
  claim deadline nor eligibility can be established here.
- Show the purchase window and UTC retrieval time. The campaign gives
  calendar dates without a time zone. Flag past or future windows using
  the Sydney calendar for the date check. The purchase start populates
  `latest_data`. Price and terms revision dates are unknown.
- Give the returned and advertised counts and any skipped one-based
  positions with their `skipped_names`. Only a single complete grid is supported. Exit 2 means
  invalid input or a filter miss on a populated grid, 3 missing time zone, 4 blocked or limited,
  5 network failure, 6 changed or unverifiable data.

© Festool Australia, Euro Tooltechnic Pty Ltd. All rights reserved.
The [terms and conditions](https://www.festool.com.au/terms-and-conditions)
cover sale and supply. No open licence or commercial reuse grant identified.
See [source notes](references/source-notes.md).

A complete campaign grid showing zero items exits 0. The promotion’s availability remains unknown.
