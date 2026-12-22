# Source notes

- Primary owner: the nine shops below
- Primary source: https://petdirect.co.nz
- Declared outbound hosts: petdirect.co.nz, www.petdirect.co.nz, petstock.co.nz, www.petstock.co.nz, animates.co.nz, www.animates.co.nz, petcentral.co.nz, www.petcentral.co.nz, babyfactory.co.nz, www.babyfactory.co.nz, babycity.co.nz, www.babycity.co.nz, babyonthemove.co.nz, www.babyonthemove.co.nz, naturebaby.co.nz, www.naturebaby.co.nz, thewarehouse.co.nz, www.thewarehouse.co.nz
- Access mode: html-readonly
- Authentication: none
- Data licence: none stated; see terms below
- Last verified: 2026-12-22

## What each shop is asked

| Shop | Request | Brand | Barcode | Stock |
|---|---|---|---|---|
| Petdirect | `/search?q=`, data in `window.__SERVER_STATE__` (first 24 products) | yes | no | yes |
| Petstock | `/sitemap.xml` and the sitemaps it lists (about 2 MB), then up to `--limit` product pages | yes | no | yes |
| Animates | `/rest/default/V1/search`, then up to `--limit` pages at `/catalog/product/view/id/` | yes | no | yes |
| Pet Central, Baby On The Move, Nature Baby | Shopify `/search/suggest.json` (10 results), then up to `--limit` `/products/<handle>.js` | yes | yes, or an EAN in the SKU | yes |
| Baby Factory | `/search?q=`, data in `window.category` (first page) | yes | no: its `barcode` is a seven-digit item code | rarely |
| babycity | `/shop?search=` (first page) | no | sometimes, as the item code | no |
| The Warehouse | `/search/updategrid?q=` (first 32) | yes | yes | yes |

- Petstock's own search needs a key from its site code, so this skill does not use it. It opens the products whose address has the most words searched for, and at least half of them, because a colour or brand may be only on the product page. An address does not show everything its page says, so `more_results` is true unless every product was opened, and `search_note` says why.
- The Warehouse fills a search it cannot answer with unrelated products. Results lacking a word searched for are dropped and counted in `other_results_ignored`.
- Barcodes need a valid check digit. Codes in the ranges reserved for a shop's own use are ignored, as is a barcode one shop puts on two products.
- babycity states no brand. A brand is filled in only when the title starts with one another shop states. Otherwise it can match by barcode only.
- Requests carry this skill's own name, except at Petstock and The Warehouse, which answer only browser-style headers. A browser check or refusal is reported as `blocked` and never retried through a proxy.

## Terms, read 22 December 2026

| Shop | robots.txt on the path used | Terms |
|---|---|---|
| [Petdirect](https://petdirect.co.nz/terms-and-conditions) | disallows `/search` | nothing found on automated access |
| [Petstock](https://www.petstock.co.nz/pages/terms-and-conditions) | allows it; disallows `/search`, which is not used | no reproduction of content without written consent, no commercial use |
| [Animates](https://www.animates.co.nz/terms) | disallows `/catalog/product/view/` | nothing found on automated access |
| [Pet Central](https://petcentral.co.nz/policies/terms-of-service) | allows it | nothing found on automated access |
| [Baby Factory](https://www.babyfactory.co.nz/terms) | disallows `/search?` | nothing found on automated access |
| [babycity](https://www.babycity.co.nz/terms-and-conditions) | allows it | no reproduction or use of content without written consent |
| [Baby On The Move](https://babyonthemove.co.nz/pages/terms-conditions) | allows public product pages | nothing found on automated access |
| [Nature Baby](https://www.naturebaby.co.nz/pages/terms-conditions) | allows it | nothing found on automated access |
| The Warehouse | disallows addresses with `q=` | not read: the page refused our requests |

"Nothing found" means a keyword search of the page, not legal advice. Raw Essentials' [terms](https://www.rawessentials.co.nz/p/terms) prohibit using the service to "spider, crawl, or scrape", so it is not read.
