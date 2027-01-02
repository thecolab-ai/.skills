---
name: kapiti-playgrounds
description: "Find Kāpiti Coast playgrounds in New Zealand by name, suburb or amenities such as accessible play, accessible toilets, fully fenced areas, flying foxes and swings. Returns council directory addresses and links. No live opening or safety checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "kapiti-coast"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Kāpiti Coast District Council"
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
  thecolab.source_url: "https://www.kapiticoast.govt.nz/explore-kapiti/recreation/parks-and-reserves/parks/"
  thecolab.allowed_domains: "www.kapiticoast.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kāpiti Coast playgrounds

Search the [council playground directory](https://www.kapiticoast.govt.nz/explore-kapiti/recreation/parks-and-reserves/parks/) by one or more filters.

Some cloud requests return HTTP 403. Use a home connection if blocked and keep requests separate.

```bash
python3 skills/kapiti-playgrounds/scripts/cli.py find --location Otaki --amenity "Fully fenced"
python3 skills/kapiti-playgrounds/scripts/cli.py find --amenity "Accessible play" --amenity "Accessible toilet" --json
python3 skills/kapiti-playgrounds/scripts/cli.py find --name "Marine Gardens" --json
```

- Use a name fragment or exact location and amenity labels. Case, punctuation and macrons are optional. An unknown label returns the available choices. Repeat `--amenity` to require every tag.
- Each result gives the address, location, listed amenities and detail link. Show the total matches and use `--offset` and `--limit` (default 5, maximum 10) for the next slice until `paging_complete`.
- Quote the council's tags. “Accessible play” and “Accessible toilet” are separate. Missing tags do not establish absence. The page has no update date. Report freshness, temporary closures and equipment condition as unknown.
- The [council's conditions of use](https://www.kapiticoast.govt.nz/legal-notices/copyright-and-conditions-of-use/) reserve copyright and limit use to what the Copyright Act 1994 permits. Republishing any substantial part requires prior written permission. Link to the listings and keep extracts small.

See [source notes](references/source-notes.md) for parsing and verification. Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live query.
