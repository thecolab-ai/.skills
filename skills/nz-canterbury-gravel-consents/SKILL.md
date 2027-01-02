---
name: nz-canterbury-gravel-consents
description: "Look up gravel extraction consents and permitted gravel takes in Canterbury rivers on Environment Canterbury's (ECan) register, by river, district, consent number or near a point: the site, status, largest recorded volumes, start, expiry and stop-digging dates, and a link to the consent. Use it for \"who may take shingle or gravel from this river, until when\" without holder names. Not for quarries on dry land, other regions, consent conditions, or how much was really taken."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Environment Canterbury"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://gis.ecan.govt.nz/arcgis/rest/services/Public/Resource_Consents_Active/MapServer"
  thecolab.allowed_domains: "gis.ecan.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canterbury gravel consents

Environment Canterbury's (ECan) register of gravel (shingle) extraction from riverbeds: resource consents, permitted activities and small older takes, with site, dates and volume limits.

```bash
python3 scripts/cli.py consents --river Waimakariri --status active
python3 scripts/cli.py consents --district Ashburton --limit 10 --json
python3 scripts/cli.py consents --consent CRC231354
python3 scripts/cli.py consents --lat -43.45 --lon 171.95 --radius-km 10
```

- One result is one site. A consent can have several sites: `meta.matched` counts sites and `meta.consents_matched` counts consents.
- `--river` looks in the site, location and catchment names. Sites that match only by their catchment, often on another river, come last and are marked `matched_by_catchment_only`. The register has spelling mistakes ("Waimakiriri", "Ophihi"), so for a full list also try `--district` or a point.
- `--status` is `active`, `inactive` or `application` (not yet decided). All three show by default.
- `--consent` also finds later versions, such as CRC123456.1 or CRC123456A.
- Otherwise newest start date first, 20 at a time. `--offset` reads on.

## Read the answer correctly

- Give `consent_status`, `expires` and `cease_excavation` together. A consent can be "Issued - Active" after its date to stop digging. The notes name those.
- Do not say that someone may dig today, or that digging is unlawful. The conditions are not here: open `consent_url`.
- **Volumes have no unit in the register.** Say so. They are limits, not amounts taken.
- Keep the three volumes apart: this site per year, the consent per year, and over the consent's life. Do not add them up. Null includes 0 and -1, which the skill treats as missing. ECan does not define those values here.
- Many small "De Minimis" takes from about 2009 have no start or expiry date but are still marked active. Say that the dates are missing.
- No match does not show that nobody may take gravel there. Quarries on dry land are mostly not here.
- `meta.latest_data` is the newest start date read. The register gives no update date.
- If `meta.partial` is true, say what is missing from `meta.notes` and `meta.skipped`.

Holder names and comments are never requested. For who holds a consent, give the `consent_url`.

ECan's map server sometimes pauses, so a search can take from 5 seconds to most of a minute.

[Point](https://www.arcgis.com/home/item.html?id=cd254ba8e830477082078df42b6415fc) and [area](https://www.arcgis.com/home/item.html?id=4514d2124dc44fb3936b0008ebb79795) datasets: CC BY 3.0 NZ, credit Environment Canterbury and Canterbury Maps. For water takes use `nz-water-takes`.

[Source notes](references/source-notes.md) covers fields and checks. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for two live lookups.
