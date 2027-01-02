---
name: nz-retrolens
description: "Find historic New Zealand aerial photographs that cover a property or place, from Retrolens: the date each frame was taken, survey, run, photo number, scale, colour or black and white, and links to the thumbnail and frame details. Use for \"are there old aerial photos of this address from the 1940s or 1960s?\", past land use, or looking up a Retrolens or Crown survey frame. Needs a latitude and longitude. Does not cover satellite or current imagery, georeferenced mosaics (use nz-stac), ground-level photos, or high-resolution downloads."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "heritage"
  thecolab.source_owner: "Retrolens (Te Uru Kahika)"
  thecolab.source_type: "mixed"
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
  thecolab.source_url: "https://services1.arcgis.com/ligOmcZkuYGDjlNm/arcgis/rest/services/Retrolens_Refresh_Data/FeatureServer/1"
  thecolab.allowed_domains: "services1.arcgis.com,files.interpret.co.nz,retrolens.co.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Retrolens historic aerial photos

`scripts/cli.py` searches the frame outlines behind [Retrolens](https://retrolens.co.nz/), about
347,000 photographs taken from 1937 to 2004.

```bash
python3 scripts/cli.py flights --lat -41.2865 --lon 174.7762
python3 scripts/cli.py frames --lat -41.2865 --lon 174.7762 --decade 1950s --limit 5 --json
python3 scripts/cli.py frame CROWN_70_E_7
```

- `flights` answers "when was this place photographed?": one line for each survey and date over the
  point, oldest first, with the number of frames.
- `frames` lists the individual photographs, oldest first, with the few undated ones ahead of them.
  Repeat `--decade` (1930s to 2000s) for more than one. `--scanned` keeps only frames with an image
  online. `--limit` and `--offset` read further pages.
- `frame` looks up one photograph by its Retrolens file name.
- Turn an address into WGS84 coordinates first. The skill does not look addresses up.

## Answering

- Give `date_taken`, survey, run and photo number, and the `thumbnail_url`. `scale` 7900 means 1:7,900,
  and a smaller number shows more detail.
- Frame outlines are approximate. A place near an edge may be just outside the picture, so tell the
  person to check the thumbnail. Neighbouring frames of one flight often show the same place.
- An empty result means this catalogue has no frame over that point. Other photographs may exist in
  the wider Crown archive.
- `scanned: false` frames are listed in the catalogue with no image, so they have no links.
- The full-size image comes from the Retrolens website, on request. This skill does not fetch it.
- `latest_data` is when the catalogue changed, not when photos were taken.

Retrolens releases the images under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and says the information is not checked for
accuracy or completeness. Credit Retrolens and keep the frame's copyright mark. Look up places as
asked and do not bulk download. Read [source notes](references/source-notes.md) before changing the
parser. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
