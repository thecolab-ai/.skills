---
name: nz-waikato-coastal-permits
description: "Look up coastal permits held or applied for in the Waikato region, New Zealand. Lists moorings, jetties, boat ramps, wharves, seawalls, marinas, marine farms and other coastal works on Waikato Regional Council's consent register, near a point (Whitianga, Coromandel, Raglan, Kawhia, Tairua, Whangamata) or by consent number, with status, start and expiry dates. Not for vacant moorings, whitebait stands, other regions, land or water-take consents, or advice on whether a permit is needed."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Waikato Regional Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services/WDP_AUTH_ACTIVE_RESOURCE_CONSENTS_EXT/FeatureServer/0"
  thecolab.allowed_domains: "services.arcgis.com,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Waikato Coastal Permits

Read the coastal records on Waikato Regional Council's public consent register: the
[active consents layer](https://www.arcgis.com/home/item.html?id=65aec83c68294b28b9e7dca376228904) and the
[lodged applications layer](https://www.arcgis.com/home/item.html?id=597f2ef844dc4ba787ec1ac0a6d00956).
Run from this skill directory. Every command takes `--json`.

```sh
python3 scripts/cli.py permits --near=-36.835,175.712 --radius-km 2 --purpose mooring
python3 scripts/cli.py permits --bbox 174.8,-37.85,174.95,-37.75 --limit 10 --json
python3 scripts/cli.py applications --near=-36.835,175.712 --radius-km 5
python3 scripts/cli.py record AUTH140110.01.01
python3 scripts/cli.py record APP147245 --json
python3 scripts/cli.py purposes
```

## How to ask

- The register has no bay names. Turn the place into coordinates first. `--near` is latitude,longitude and `--bbox` is
  west,south,east,north. Put an equals sign after `--near`, because the value starts with a minus.
- For "what is around this bay", run both `permits` and `applications`.
- `--purpose` matches words in the council's own label, such as `mooring`, `jetty`, `mussel`, `marina` or
  `protection`. Unknown words are refused with the list of labels. `purposes` prints them.
- `--limit` defaults to 50. `meta.total` is the full count and `meta.next_offset` the next page.
- `--format geojson` gives a FeatureCollection with one MultiPoint per record.

## Reading the answer

- One record is one consent. `points` holds its mapped points inside the area asked for, so a pipeline or a farm can have
  several. Use `record` for all of them.
- `council_status` and `section_124_status` are the council's words. `Expired - S.124 Protection` means the council shows an
  expired consent that is still protected. Do not turn it into "expired" or "current".
- `commenced`, `expires` and `lodged` are calendar dates. `null` means the council gives none. `commenced` can be in the future.
- **The applications layer lags.** `meta.newest_lodgement_in_region` is the newest coastal application in it. When the
  warning says later ones are probably missing, repeat that, above all with an empty answer.
- `permits_now_listed` names permits already on the register for the same application. The application may be decided.
- Inland dams are filed with coastal records. They are left out, and a warning counts them. `record` still finds one by number.
- A partial answer names each unreadable record in `meta.skipped`. Report it.

## Limits

Holder and applicant names, addresses and descriptions are never requested. The council does not check mapped
locations. A record does not show a vacant mooring, a usable ramp, a safe position, or permission for anyone else, and a
missing one does not show that a structure is unlawful. Whitebait stands are a separate group and are not covered. For
Northland moorings use `northland-moorings`.

## Terms

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit Waikato Regional Council. The council adds that the data may
be subject to the Privacy Act. [Esri's service terms](https://www.esri.com/en-us/legal/terms/web-site-service) prohibit systematic
harvesting, so ask about one place at a time. Field and error detail is in
[references/source-notes.md](references/source-notes.md). `scripts/smoke_test.py` checks the live source.
