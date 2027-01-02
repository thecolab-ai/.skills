---
name: nz-nhcover
description: "Look up New Zealand NHCover home and land limits, levy, excess, exclusions and changes from EQCover in Natural Hazards Commission guidance. No individual cover decisions or claim history."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Natural Hazards Commission Toka Tū Ake"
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
  thecolab.source_url: "https://www.naturalhazards.govt.nz/insurance-and-claims/about-nhcover/"
  thecolab.allowed_domains: "www.naturalhazards.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ natural hazards cover

For non-commercial use only. This site refuses some cloud servers. Run it from a home connection.

```sh
python3 skills/nz-nhcover/scripts/cli.py excess --json
python3 skills/nz-nhcover/scripts/cli.py land --json
```

Choose one of `overview` (includes hazards and levy), `home`, `land`, `excess`,
`exclusions`, `notices` or `changes` (historical caps and levy). Omit
`--json` for text. Each call checks seven sections of one [NHC page](https://www.naturalhazards.govt.nz/insurance-and-claims/about-nhcover/)
and returns the selected text with list markers. Keep the insurance conditions
and transition text in `meta.insurance_and_transition` with the answer
(already included in `overview`). Use `meta.covered_hazards` with `home`,
`land` and `exclusions` for the scope of each hazard. On `home` retain the
policy timing in `meta.cap_and_levy_changes`. Quote `meta.note` if any
unrelated topics were skipped. Distinguish the date damage first occurred
from the claim date. Preserve GST wording, limits, exceptions and NZ dates.
Amounts are NZD. The page has no stated update date, so freshness is unknown.
Retrieval is UTC. No decisions on claims, personal insurance or property history.

Attribute extracts to naturalhazards.govt.nz, owned by Natural Hazards Commission
Toka Tū Ake. [Terms](https://www.naturalhazards.govt.nz/disclaimer/) apply
[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) unless otherwise
stated. Indicate formatting changes. Images, logos and third-party material
are outside this lookup. See [source notes](references/source-notes.md).
