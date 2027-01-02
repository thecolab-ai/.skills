---
name: qld-crocodile-sightings
description: "Queensland, Australia public crocodile sightings from QWildlife. Find cases by council area, reported status, sighting ID or map box with observation dates, species and locations. Includes tracks and older cases. No animal counts, real-time warnings or safety assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Queensland Government, QWildlife"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/QWise/CrocodileSightingsPublicView/FeatureServer/0"
  thecolab.allowed_domains: "spatial-gis.information.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland crocodile sighting cases

Look up cases listed in the [Queensland crocodile sightings dashboard](https://www.qld.gov.au/environment/plants-animals/animals/living-with/crocodiles/crocodile-sightings/crocodile-sightings-dashboard).
Never use reports or their absence to infer safety, presence or current whereabouts.

```bash
python3 scripts/cli.py --lga Cairns
python3 scripts/cli.py --lga Townsville --json
python3 scripts/cli.py --bbox 145,-18,146,-16 --format geojson
```

- Omit filters for all listed cases. Combine part of the LGA name, exact
  `--id`, exact `--status` (such as `Under Investigation`) and a map
  box. Text ignores case. Unknown values fail. Boxes use WGS84 decimal
  degrees west,south,east,north. GeoJSON points are longitude, latitude.
- Report the sighting ID, observation, species, LGA, public case status
  and sighting date together with attribution, link and UTC retrieval
  time. Blank species and unclassified observations are null. The label
  Unsure is retained. A report can be about tracks or a slide.
- Dates are sighting times in Queensland AEST (UTC+10), independent of
  the ID. The newest selected observation supplies `latest_data`.
  Publication and status update times are unknown. Cases can be added
  after assessment and older sightings may remain listed. Flag records
  over 30 days old. These results have no fixed observation window.
- Total counts public cases before filters. Several reports may concern
  one animal. Coverage is partial even when all cases load. Exact count
  and transfer checks must pass. See [source notes](references/source-notes.md).

[Public layer](https://spatial-gis.information.qld.gov.au/arcgis/rest/services/QWise/CrocodileSightingsPublicView/FeatureServer)
© State of Queensland (Department of Environment and Science) 2022.
The [Queensland copyright notice](https://www.qld.gov.au/legal/copyright)
defaults to [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
for covered material, subject to exceptions including third-party content
and other agency terms. Retain the notice, link the source and licence,
and identify filtering, projection and time conversion. The dashboard
offers CSV export. No separate commercial licence identified for the
layer. Check permissions for reuse.
