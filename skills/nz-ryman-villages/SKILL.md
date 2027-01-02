---
name: nz-ryman-villages
description: "Search Ryman Healthcare retirement villages in New Zealand by name, location or postcode and filter by listed living or care options such as townhouses, assisted living, respite or dementia care. Includes planned village labels, addresses and links. No prices, confirmed vacancies, care assessments or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Ryman Healthcare"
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
  thecolab.source_url: "https://www.rymanhealthcare.co.nz/retirement-villages"
  thecolab.allowed_domains: "www.rymanhealthcare.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ryman Healthcare retirement villages

Find villages in the [Ryman NZ directory](https://www.rymanhealthcare.co.nz/retirement-villages). Give the village link, address, public card phone when shown, directory region and listed living and care options.

```bash
python3 skills/nz-ryman-villages/scripts/cli.py "New Plymouth" --option dementia --json
python3 skills/nz-ryman-villages/scripts/cli.py Taupo --json
python3 skills/nz-ryman-villages/scripts/cli.py 0626 --json
```

- Search by name, address or region substring, ignoring case, accents, apostrophes, repeated spaces and dash style. Four digits match an address ending in that postcode. Some addresses omit postcodes. Directory regions can differ from actual towns.
- Optionally choose one tag with `--option` from `townhouse`, `apartment`, `assistedliving`, `resthome`, `hospital`, `dementia`, `respite`, `palliativecare`. Display labels such as `--option "Assisted Living"` also work. Omit `--json` for text. All matching directory cards are returned in one response. A miss in a populated directory exits 2.
- **Report the development label first** when present. Planned and under-construction villages can have care tags for future services. A null label gives no assurance that a village is open. Do not infer care availability, clinical suitability, fees or vacancies.
- Give the UTC retrieval time. The directory supplies no update date. `meta.scanned` counts public cards and `meta.total` counts matches. Report any unverified card or map records named in `meta.skipped_rows` and counted in `meta.skipped_count`. A miss with skipped records exits 6.
- [Ryman Healthcare](https://www.rymanhealthcare.co.nz/retirement-villages) marks the site © Ryman Healthcare and links a [privacy policy](https://www.rymanhealthcare.co.nz/privacy-policy). No open licence or commercial reuse grant was identified. Check permission for redistribution.

See [source notes](references/source-notes.md) for parsing and checks.

A directory with no village cards exits 6, because the page has no message that confirms zero villages.
