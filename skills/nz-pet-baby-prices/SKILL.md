---
name: nz-pet-baby-prices
description: "Compare current pet and baby product prices across nine NZ online shops: Petdirect, Petstock, Animates, Pet Central, Baby Factory, babycity, Baby On The Move, Nature Baby and The Warehouse. Use for questions like where is this dog food, cat food, cot, pram or nappy pack cheapest, or what does the 8kg bag cost at each shop. Gives pack size, price per kg, litre or item, stock and link, and names any shop that was blocked. Not for supermarkets or pharmacies, price history, delivery costs or buying."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data; some shops answer only New Zealand connections"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "Petdirect; Petstock; Animates; Pet Central; Baby Factory; babycity; Baby On The Move; Nature Baby; The Warehouse"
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
  thecolab.source_url: "https://petdirect.co.nz"
  thecolab.allowed_domains: "petdirect.co.nz,www.petdirect.co.nz,petstock.co.nz,www.petstock.co.nz,animates.co.nz,www.animates.co.nz,petcentral.co.nz,www.petcentral.co.nz,babyfactory.co.nz,www.babyfactory.co.nz,babycity.co.nz,www.babycity.co.nz,babyonthemove.co.nz,www.babyonthemove.co.nz,naturebaby.co.nz,www.naturebaby.co.nz,thewarehouse.co.nz,www.thewarehouse.co.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# NZ pet and baby prices

Searches nine shops at once and groups the offers that are the same product in the same pack size.

## Commands

```bash
python3 skills/nz-pet-baby-prices/scripts/cli.py compare "royal canin mini adult 8kg" --kind pet
python3 skills/nz-pet-baby-prices/scripts/cli.py compare "skip hop" --kind baby --json
python3 skills/nz-pet-baby-prices/scripts/cli.py compare 816523025075
python3 skills/nz-pet-baby-prices/scripts/cli.py shops
```

- `compare <product or barcode> [--kind pet|baby|all] [--shops id,id] [--limit 1-8] [--json]`
  - Put a pack size in the query (`8kg`, `12x85g`, `24 pack`) to see only that size.
  - `--limit` is how many product pages to open at each shop that needs them (default 4).
- `shops [--json]` lists the shop ids, and the shops not covered.

## Reading the answer

- **Same product:** `matched_by` is `barcode` (same barcode, and no stated size, flavour, colour or stage that differs), or `brand_size_name` when brand, pack size and every identifying word agree. Anything in doubt is `null`: a different, unclear or unstated size, flavour, colour, life stage, or dog against cat. Never present those offers as one product.
- **Pack size:** `pack_size` is null when the shop does not state it or it could mean two things; `pack_size_note` says which. A 2 x 2 kg pack is not a 4 kg bag.
- **Unit price:** per kg, litre or item, from the stated size. There is none for an unclear size, or for things like bottles, where the volume is capacity.
- **Price:** `price_type: member` needs that shop's membership; tell the user. `list_price_nzd` is the shop's own usual or recommended price. Delivery is not included.
- **Stock:** online stock as the shop states it. `unknown` means it is not stated: babycity never states it and Baby Factory rarely does.
- **Time:** `price_time` is when this command read the price (UTC). The shops do not date their prices.

## Always say what was not checked

- Each shop in `shops` has a status: `ok`, `no_match`, `no_price` (it lists the product without a price), `partial`, `blocked`, `unavailable`, `changed` or `not_checked`. Name every shop that is not `ok` or `no_match`. When the search names a pack size, status and `offers` are for that size only. Blocked does not mean it lacks the product.
- `more_results_at` names shops where some products or results were not read. The product may be among them; use a fuller name or a higher `--limit`.
- A search that says "food" leaves out toys, treats, bowls, litter and supplements. Search for those by name.
- Petstock is searched by the words in its product addresses, so it can always miss a product. Its `no_match` is not proof that it lacks one.
- `other_titles_seen` shows results left out because they lack a word searched for. Shops name things differently: Animates sells "Mini Dry Dog Food" where others say "Mini Adult". Offer these as possible matches only.
- Exit codes: 2 bad input, 4 every shop asked was blocked, 5 unreachable, 6 page format changed.

## Where it works

Checked 22 December 2026. All nine shops answered from a New Zealand connection. From an overseas server Petstock, Animates and babycity refused. Run it from New Zealand for a full answer.

## Terms

Check that your use is allowed. robots.txt disallows automated access to paths this skill reads at Petdirect, Animates, Baby Factory and The Warehouse. babycity and Petstock prohibit reusing site content without consent. Raw Essentials is left out because its terms prohibit crawling and scraping. Details are in `references/source-notes.md`.

Each command makes one bounded set of requests, one at a time per shop. There is no login, cart or order.

## Files

- `scripts/cli.py` commands; `scripts/shops.py` one reader per shop; `scripts/matching.py` sizes, barcodes and matching
- `references/source-notes.md` endpoints, terms and limits
