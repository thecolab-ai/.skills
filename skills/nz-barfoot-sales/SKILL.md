---
name: nz-barfoot-sales
description: "Look up public New Zealand residential property listings for sale by suburb at Barfoot & Thompson. Get advertised prices or sale terms, bedroom, bathroom and car space counts, open home times, land and floor areas when shown and listing links. Personal non-commercial use only. Excludes First Look, hidden listings, rentals, valuations and confirmed sales."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Barfoot & Thompson"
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
  thecolab.source_url: "https://www.barfoot.co.nz/properties/residential/for-sale"
  thecolab.allowed_domains: "www.barfoot.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Barfoot & Thompson residential sales

Look up one suburb and page of [residential properties advertised for sale](https://www.barfoot.co.nz/properties/residential/for-sale). For personal non-commercial use only.

```bash
python3 skills/nz-barfoot-sales/scripts/cli.py Takapuna --json
python3 skills/nz-barfoot-sales/scripts/cli.py Henderson --page 2 --json
python3 skills/nz-barfoot-sales/scripts/cli.py "Mt Wellington" --json
```

- Use a suburb name. Macrons, apostrophes, spaces and dashes are accepted. The site can echo invalid names while returning unrelated properties. Require every included suburb to match. Omit `--json` for text.
- Give the listing URL, reference, advertised terms and source. Dollar prices are NZD. Preserve units on areas and incomplete deadline dates as printed. An unshown area or zero room or car count becomes null. `car_spaces` is the listing’s car count. Parking type is unknown. Preserve `next_open_home` as printed. No timezone or confirmation is implied. Never assume a deadline year, sale outcome or availability. Listing and page dates are unknown. Retrieval is UTC.
- State the page number, returned count and exclusions. `reported_total` counts all site results including restricted cards. First Look, partially hidden and disabled cards are excluded. Report `skipped_count` and `skipped` on partial responses. These invalid cards are included in `excluded_on_page`. `paging_complete` means no next page. `complete` means this response covers the full advertised total. Results can move between requests.
- [Barfoot & Thompson's terms](https://www.barfoot.co.nz/global/legal-documents/terms-of-use) reserve copyright to the company or licensors. Personal non-commercial use only, with downloading limited to one computer hard drive. No copying, publication, transmission, distribution, commercial exploitation or derivative works. Keep results for private reference.

See [source notes](references/source-notes.md) for parsing and limitations.

Barfoot & Thompson robots.txt excludes Bytespider.
