---
name: nt-rest-areas
description: "Find Northern Territory, Australia road rest stops on the Stuart, Barkly and Victoria highways. Look up listed facilities, distances and camping or closure notes by stop or highway. Excludes live access, route planning and current permission."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nt.gov.au/driving/safety/road-rest-stops-in-nt"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory highway rest stops

Run from the skill folder. One request reads the [NT Government rest stop tables](https://nt.gov.au/driving/safety/road-rest-stops-in-nt).

```bash
python3 scripts/cli.py --stop 'Manton Dam'
python3 scripts/cli.py --highway stuart --stop 'Devils Marbles' --json
python3 scripts/cli.py --highway barkly --stop border --json
python3 scripts/cli.py --highway 'Stuart Highway' --facility 'camping fees' --json
```

Omit filters to list all entries. Combine filters to narrow the results.
- Highway choices are `stuart`, `barkly` and `victoria`, optionally followed by Highway or Hwy.
- `--stop` matches part of the name including closure notes. It treats Mt. and Mount alike, ignores periods and treats slashes as spaces.
- `--facility` searches within each listed facility or note. Singular and plural forms of toilets, shelters, barbecues and tables match. A match for `camping` includes prohibitions. Always report the full note.

Matching ignores case, accents and quotes and treats dashes as spaces.

Quote the highway, section and full stop name including closure notes. Keep direction and reference place with each source distance in kilometres. **Distances can disagree between entries.** Report the listed facilities and any camping limits or fee wording together. A blank or omitted cell means unknown. A water listing does not establish drinkability.

Give the link, page modification date, UTC retrieval time, total and any skipped rows. The page can be old. Generation time in Darwin (ACST, UTC+9:30) describes page delivery only. Current access, overnight permission and facilities remain unverified. HTTP 403 can occur. See [source notes](references/source-notes.md).

[NT Government copyright](https://nt.gov.au/page/copyright-disclaimer-and-privacy) limits reproduction and reuse to fair dealing for private study, research, criticism or review, or express Creative Commons terms. No CC licence was identified for this list.
