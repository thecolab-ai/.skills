---
name: auckland-artworks
description: "Search New Zealand’s Auckland Art Gallery Toi o Tāmaki collection by keyword. Check an individual artwork’s accession number, date, medium, dimensions, display status and copyright label. No exhibition listings, image downloads or reuse decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Auckland Art Gallery Toi o Tāmaki, Tātaki Auckland Unlimited"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.aucklandartgallery.com/explore/art-and-artists"
  thecolab.allowed_domains: "www.aucklandartgallery.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Artworks

Look up individual works in [Art and artists](https://www.aucklandartgallery.com/explore/art-and-artists).
Cite the record link and credit © Tātaki Auckland Unlimited, Auckland Art Gallery Toi o Tāmaki.

```sh
python3 skills/auckland-artworks/scripts/cli.py search carving --json
python3 skills/auckland-artworks/scripts/cli.py search carving --page 2 --json
python3 skills/auckland-artworks/scripts/cli.py show 5969/carved-native-staff
python3 skills/auckland-artworks/scripts/cli.py show 5971/carved-native-staff --json
```

- Search 1–120 characters by the gallery's keyword relevance. Return the page, total, title, artist attribution, production date and `key`. Keywords can match subjects or titles. Preserve artist roles. A title alone may identify several works.
- Use `artist_urls` for the gallery profiles linked to each work. Keep the printed attribution and roles. A keyword can match the subject of a portrait even when someone else made it.
- Search returns one page of up to 12 works. Follow `next_page` until null as needed. `paging_complete` means the request covered all matches. Report any `meta.skipped_count` and `meta.skipped` cards. The gallery total includes those cards.
- Pass an exact `key` to `show`. Report the accession number and preserve any qualifications, units, display and copyright labels. Missing fields are unknown. Dates refer to production. Catalogue freshness is unknown and retrieval time is UTC. Confirm display before visiting.
- [Gallery terms](https://www.aucklandartgallery.com/terms-of-use) incorporate [Tātaki Auckland Unlimited conditions](https://aucklandunlimited.com/terms-conditions). No commercial exploitation. Reproduce information accurately with source and copyright attribution for informational purposes, avoiding misleading or derogatory use. Trademarks have separate conditions. Check rights for each work. No images are retrieved.

See [source notes](references/source-notes.md).

A confirmed empty search succeeds (exit 0) with an empty results list. Collection coverage remains unknown.
