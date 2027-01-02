---
name: sa-drinking-water
description: "Look up tap water hardness, pH, fluoride and selected mineral averages by South Australian suburb or postcode in SA Water’s drinking water profiles. Shows all possible supply systems. No current safety verdict or household-specific tests."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.category: "health"
  thecolab.source_owner: "SA Water"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.sawater.com.au/water-and-the-environment/safe-and-clean-drinking-water/your-drinking-water-profile"
  thecolab.allowed_domains: "www.sawater.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SA Water drinking water profiles

Run with Python 3.10+ and Australia/Adelaide time zone data from this directory.
This site sometimes refuses cloud servers. Use a home connection if blocked.

```sh
python3 scripts/cli.py "Aldinga Beach"
python3 scripts/cli.py 5000 --json
```

Supply the exact suburb or town (case insensitive), or a four-digit postcode.
Report every matching system with its listed localities. Some suburbs span
supply boundaries. The results cannot identify an individual property's supply.

SA Water publishes 12-month averages. Give the period end (Adelaide date),
source, units and UTC retrieval time. The selection covers international
hardness, pH, fluoride, calcium, magnesium, sodium, total dissolved solids and
alkalinity. Preserve less-than signs. A missing measurement or an unavailable
average appears as null and sets `meta.partial`. Never substitute zero.
These figures do not establish current water safety or describe individual taps.

Source and terms — [SA Water, Your drinking water profile](https://www.sawater.com.au/water-and-the-environment/safe-and-clean-drinking-water/your-drinking-water-profile).
See “A note about the data” on that page. SA Water limits liability for data
errors where permitted by law. Its [copyright link](https://www.sawater.com.au/about-us/how-we-operate/policies/privacy-policy)
opens the privacy policy. No explicit licence for these downloads was found.
Check reuse rights with SA Water, especially for commercial redistribution.

See [source notes](references/source-notes.md) for coverage and failure checks.
