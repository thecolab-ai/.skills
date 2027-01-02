---
name: nz-linz-camping-areas
description: "Look up the five free LINZ camping areas in New Zealand: Bendigo, Lowburn, Jacksons Inlet and Champagne Gully around Lake Dunstan and Cromwell, and Pines Camp by Lake Pukaki. Use for: how many nights can I stay, are tents allowed, are there toilets, are self-contained vans allowed, where is it, are fires allowed. Not DOC campsites, council freedom camping, bookings or whether a site is full."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "recreation"
  thecolab.source_owner: "Toitū Te Whenua Land Information New Zealand"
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
  thecolab.source_url: "https://www.linz.govt.nz/products-services/camping-areas/camping-areas-central-otago-and-south-canterbury"
  thecolab.allowed_domains: "www.linz.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# LINZ camping areas

Reads the LINZ page [Camping areas in Central Otago and South Canterbury](https://www.linz.govt.nz/products-services/camping-areas/camping-areas-central-otago-and-south-canterbury).

```bash
python3 skills/nz-linz-camping-areas/scripts/cli.py --json
python3 skills/nz-linz-camping-areas/scripts/cli.py "jacksons inlet"
python3 skills/nz-linz-camping-areas/scripts/cli.py --tents --toilets --json
```

The optional words match a site's name, location or district. `--tents` and `--toilets` keep only sites that the page says have them. An unknown name is an error that lists the sites. The page does not name the lakes, so for Lake Dunstan or Lake Pukaki list all five sites.

## Reading the answer

- Quote `maximum_stay` as written. "3 nights in each calendar month" is not the same as three nights in a row or in any 30 days.
- `tents`, `toilets` and `self_contained_vehicles` are true, false or null. Null means the page does not say, so do not guess. The page does not say what applies to vehicles that are not self-contained. Point to the notice.
- `published` holds every line the page gives for the site, such as a closure. Read it before you answer. `notice_url` is LINZ's own notice for it, a PDF this skill does not read.
- `meta.rules` holds the rules for all sites, such as no fires. `meta.introduction` says the sites are free and first come, first served.
- `meta.latest_data` is the page's own update date.
- `meta.partial` is true when a site or one of its details could not be read. `meta.warnings` names it, and also says if the page gives two different limits for one site.

This does not know whether a site is open or full today, count your nights, or decide whether you may camp.

LINZ sometimes sends an empty reply to cloud servers. The skill then exits 4. Try again later or from a home connection.

## Terms

Contains data from Toitū Te Whenua Land Information New Zealand, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise specified ([copyright](https://www.linz.govt.nz/copyright)). Keep the credit. See [source notes](references/source-notes.md).
