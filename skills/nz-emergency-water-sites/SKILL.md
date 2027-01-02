---
name: nz-emergency-water-sites
description: "Find where Porirua City Council and Wellington City Council plan to keep or hand out emergency drinking water after an earthquake or other disaster: tap stand sites, supply reserves, reservoirs, mobile tanks and emergency tanks, with their listed capacity and activation stage. Use for \"where is the emergency water near Whitby, Titahi Bay or Johnsonville?\" or \"which Porirua sites are for the public and which are reserve storage?\". Does not show whether water is available or safe to drink now, cover Lower Hutt, Upper Hutt, Kāpiti or the rest of New Zealand, or list everyday drinking fountains (use nz-water-refills)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Porirua City Council and Wellington City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "high"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services1.arcgis.com/kIwRm3UCyRHYbM8a/ArcGIS/rest/services/PCC_Community_Emergency_Water_Distribution/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Emergency water sites

`scripts/cli.py` reads two council planning lists:
[Porirua community emergency water](https://www.arcgis.com/home/item.html?id=2885423adcd548d4b2765fcbe4429978)
and [Wellington emergency water tanks](https://www.arcgis.com/home/item.html?id=c6a47fbc2317457aa1e7290c49173e55).

```bash
python3 scripts/cli.py sites --find Whitby --role "tap stand"
python3 scripts/cli.py sites --council wellington --find Johnsonville
python3 scripts/cli.py sites --lat -41.1339 --lon 174.8406 --limit 5 --json
```

- `--find` matches words in the location. Some addresses leave out the suburb, so a search by position
  finds more than a search by suburb. Suburbs that Porirua misspells ("Pukarua Bay") are found by their
  real name and shown as published.
- `--council` is `porirua` or `wellington`. With `--lat` and `--lon` the nearest come first, with
  straight-line `distance_m`.
- `--role` narrows by how the equipment is described: `tap stand`, `supply reserve`, `reservoir`,
  `mobile asset`, `spare unit`, `storage tank` (all of Wellington's) or `not clear`.

## Answering

- **These are plans, not live sites.** Nothing here shows that a site is set up, has water, is open to
  the public or is safe to drink from. In an emergency, send people to the council's and Civil
  Defence's current notices first.
- `role` is this skill's reading of the council's words, which are in `equipment`, `comments` and
  `activation`. Only `tap stand` rows describe something people would draw from. Do not send anyone to
  a `supply reserve`, `reservoir`, `mobile asset`, `spare unit` or `not clear` row.
- Wellington does not say which tanks the public would use. `In Use` describes the tank, not a tap that
  is open today.
- `activation` is Porirua's own label: High, Medium, Low, Buffer Supply, Day 3 onward or Day 7 onward.
- Quote `equipment` for size. If `capacity_conflict` is true, the number columns disagree with the
  words, so do not add them up. Porirua's numbers carry no unit in the source. Its descriptions use
  litres.
- Several rows at one address are separate pieces of equipment, not separate sites.
- If `meta.partial` is true, say which council's list is missing.

Credit each council by name. Wellington's list is [CC BY 3.0 NZ](https://creativecommons.org/licenses/by/3.0/nz/).
Porirua's item states no licence, so look up what is needed and do not
republish the list. Read [source notes](references/source-notes.md) before changing the parser. Tests:
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
