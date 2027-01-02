---
name: nz-tiny-homes
description: "Look up New Zealand Modspace transportable tiny home prices including GST, dimensions and separately priced work by bedroom count and floor area. No delivered quotes, permits or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Site Scope Ltd t/a Modspace"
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
  thecolab.source_url: "https://modspace.nz/pricing/"
  thecolab.allowed_domains: "modspace.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Modspace tiny homes

Read the manufacturer's [pricing page](https://modspace.nz/pricing/).
Run from the library root with Python 3.10+.

```sh
python3 skills/nz-tiny-homes/scripts/cli.py --sqm 38 --json
python3 skills/nz-tiny-homes/scripts/cli.py --beds 2 --sqm 70 --json
```

Omit both filters to list all models. Omit `--json` for text. Select one
or two bedrooms and exact advertised area in m². Dimensions are in metres.
The page has no stated price date. Include the UTC retrieval time, source
and model link. Counts cover one pricing page.

Give the advertised NZD figure including GST for the finished home only.
Include `meta.excluded` and preserve the conditions in
`meta.additional_cost_note`. This is a general estimate for extra work
on a typical site. Do not combine prices into a quote, assume GST treatment
of extras, infer stock or decide consent requirements.

© Site Scope Ltd t/a Modspace. All rights reserved per the
[site footer](https://modspace.nz/pricing/). No open licence found.
Credit Modspace and check permission before reuse. The site’s
[robots rules](https://modspace.nz/robots.txt) allow listed search
and answer clients and disallow listed model training crawlers.
See [source notes](references/source-notes.md).
