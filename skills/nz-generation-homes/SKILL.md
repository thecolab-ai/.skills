---
name: nz-generation-homes
description: "Find New Zealand Generation Homes house and land package links by region and URL words. Read a package page for price, floor and lot areas, bedroom and bathroom counts, subdivision and page dates. No verified availability, build costs or enquiries."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Generation Homes"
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
  thecolab.source_url: "https://www.generation.co.nz/house-and-land-packages"
  thecolab.allowed_domains: "www.generation.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Generation Homes house and land packages

Use the regional package indexes published by
[Generation Homes](https://www.generation.co.nz/house-and-land-packages).
Search matches words in URLs only. Omit the words for the full regional list.
Pass one returned URL to `show`. Space commands at least five seconds apart
for the [site request limits](https://www.generation.co.nz/robots.txt).

```bash
python3 skills/nz-generation-homes/scripts/cli.py search canterbury Amberley --json
python3 skills/nz-generation-homes/scripts/cli.py show https://www.generation.co.nz/canterbury/house-and-land-packages/downsize-without-compromise-in-amberley --json
python3 skills/nz-generation-homes/scripts/cli.py show https://www.generation.co.nz/waikato-central/house-and-land-packages/wainui-life-looks-good-from-here --json
```

Regions are `northland`, `auckland-north`, `auckland-south`,
`hamilton-waikato-north`, `waikato-central`, `bay-of-plenty`,
`central-north-island`, `canterbury` and `southern-lakes`.

- `listed` counts public sitemap links and `total` the matches. URL words
  may be generic. A missing match does not establish that no packages exist.
  A search that matches nothing in a listed region exits 2. A regional sitemap
  with no links exits 6, as that does not confirm there are no packages.
- `show` reads one public listing with two matching dollar prices. Keep the
  package name, subdivision, lot, advertised NZD price and labels together.
  Areas are square metres. This does not verify availability, inclusions,
  land titles, the final contract price or what can be built.
- `latest_data` is the latest matched sitemap modification timestamp or
  the package page modification timestamp. These carry source offsets and
  do not date the price itself. Retrieval is UTC. Omit `--json` for text.

The site footer states copyright © Generation Homes. See the site's
[privacy policy](https://www.generation.co.nz/privacy). No open licence
or commercial reuse grant identified. Attribute the publisher and link
to the listing. See [source notes](references/source-notes.md).

The site’s robots.txt asks for at least two seconds between requests.
