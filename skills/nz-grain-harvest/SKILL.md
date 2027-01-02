---
name: nz-grain-harvest
description: "Look up New Zealand wheat, barley and maize grain harvested by region, island or nationally. Get Stats NZ annual tonnes, hectares and published percentage changes with suppression flags. No yield calculations, forecasts or commodity prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Stats NZ"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.stats.govt.nz/publications/?categoryFiltersID=139&dateFiltersID=4&filters=Information+releases%2CAgricultural+production+statistics&start=0"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand grain harvest

Use the newest Stats NZ agricultural production release to compare harvests in two years ending 30 June. Maize means grain only. For silage, other crops or provincial prices, use another source.

```bash
python3 scripts/cli.py --region Canterbury
python3 scripts/cli.py --region Waikato --crop maize --json
```

Omit both filters for all of Table 8. Choose wheat, barley, maize or "maize grain". Use a full region name. For published totals use North Island, South Island or New Zealand with or without "Total", or NZ. Matching ignores case, macrons, quote styles and dash styles. Invalid names return the possible labels. The command waits ten seconds between requests.

Report current and previous tonnes or hectares alongside the published percentage change. Stats NZ rounds amounts to the nearest hundred and calculates changes before rounding. Two dashes can therefore accompany a nonzero change. A dash means nil or zero at published precision. Suppressed data appears as S in text or null in JSON. The Nelson suppression note takes precedence over dashes for the latest year and its changes. Never infer suppressed values from totals.

Give the release date and harvest years separately. Include the release and workbook URLs and UTC retrieval time. Paging refers to the harvest table only. The first page of the publication index selects the release. Report partial coverage and the skipped crop rows named in metadata. An unreadable requested row is unknown. Suppressed cells remain in the results.

Attribute the adapted table to [Stats NZ](https://www.stats.govt.nz/about-us/copyright/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise indicated. See [source notes](references/source-notes.md).

Stats NZ asks for at least 10 seconds between requests in robots.txt.
