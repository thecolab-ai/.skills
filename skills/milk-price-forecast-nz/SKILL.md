---
name: milk-price-forecast-nz
description: "What is Fonterra forecasting for the milk price this season, and how has the forecast moved? Returns the forecast Farmgate Milk Price midpoint and range in dollars per kgMS, each change since the opening forecast, and the final price, quoted from Fonterra's media releases for seasons since 2021/22. One company's forecast, not a price paid. Not for other processors, organic milk, Global Dairy Trade auction results, advance rates or payout calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Fonterra Co-operative Group Limited"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "6h for the newest releases, 30d for older ones"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.fonterra.com/nz/en/our-stories/media.html"
  thecolab.allowed_domains: "www.fonterra.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fonterra milk price forecast

Run `scripts/cli.py`. Add `--json` for full records with sources.

```bash
python3 scripts/cli.py current                      # latest forecast for this season
python3 scripts/cli.py history --season 2026/27     # every published figure this season
python3 scripts/cli.py history --season 2024/25     # a finished season, ending with the final price
```

## Reading the answer

- Seasons run June to May. The opening forecast comes out in late May and the final price in September.
- Give the midpoint, the range and the `published` date together. Say it is Fonterra's forecast in dollars per kilogram of milksolids (kgMS).
- It is **not a price paid**, and not what another processor will pay. Never multiply it into a farmer's income.
- Check the `quotes` before repeating a figure. They are the sentences the numbers came from. A null means the wording did not settle it: read the quote.
- `kind: final` is the price Fonterra announced after the season ended.
- `CHECK` or `PARTIAL` in the notes means a release or figure may be missing. During the season changeover, an unnamed forecast can leave `current` showing an older confirmed figure with `meta.complete` set to false.
- `season_basis: worked out from the release date` means the release did not name the season beside that figure.

## Terms

Fonterra's website terms bar reproducing its material without written permission, "except for media releases published in the Newsroom". The skill reads only media releases. It does not use the history table on Fonterra's investor pages, which the exception does not cover.

Two limits remain. The terms do not address commercial reuse of media releases. They also ask other websites not to link to Fonterra's pages without consent, so give the link to the user as a source but do not publish it on a website. See [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` and `scripts/smoke_test.py`.
