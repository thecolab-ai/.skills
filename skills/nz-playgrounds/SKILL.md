---
name: nz-playgrounds
description: "Look up New Zealand council playgrounds by name or address in NZ Playground Explorer. Read historical summer midday shade observations, equipment for younger children, parking, toilets, drinking fountains, seating, surface and photo month and year. No current safety, access or opening status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Cancer Society and University of Otago Research Collaboration"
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
  thecolab.source_url: "https://services1.arcgis.com/NIkwK16KnqB4PR1J/arcgis/rest/services/New_Zealand_TA_managed_playgrounds/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Playground Explorer

Look up historical observations for New Zealand council playgrounds.
Use these examples from the repository root.

```bash
python3 skills/nz-playgrounds/scripts/cli.py --name "Wellington Botanic" --json
python3 skills/nz-playgrounds/scripts/cli.py --address Dunedin --json
python3 skills/nz-playgrounds/scripts/cli.py --address Dunedin --page 2 --json
```

- Use one name or address fragment, 2–80 characters including at least
  two letters or digits. Use Latin letters A–Z, Māori vowels with macrons,
  digits, spaces or punctuation from `_#.,&'’()/-`. Quote numbered names
  such as `"Marlborough Park, Glenfield #2"`. Use public place names.
  Search text stays local. Matching ignores case, macrons, apostrophes
  and extra spacing. Commas, full stops, underscores and dashes act as spaces.
  An address match does not establish a council or suburb boundary.
- Return the matching record count and page. Each call returns up to 20
  records by ascending source ID. Follow `has_more` for later pages.
  `paging_complete` means this response alone contains every match.
- Quote the photo month and year where available. Summer midday describes
  the shade assessment, independent of when the photo was taken.
  Missing or invalid years (including `9999`) become null with a `photo_year_warning` on that record.
  Describe play equipment and spectator shade separately. Keep the notes
  even if they seem inconsistent with a rating. A spectator grade says
  little about individual seats. Missing fields and a dash in junior equipment are unknown.
  Keep amenity notes alongside the Yes/No fields. Accessible equipment
  describes the historical record only. Report omitted records with
  `skipped_count` and `skipped_ids` when present.
- These are historical assessments from public information and photographs.
  There was no site inspection. Never infer present shade, UV protection,
  accessibility, safety or opening hours. Cite the layer URL, its UTC data
  edit time (`latest_data`) and UTC retrieval time. No exact observation day is given.

Credit the Cancer Society and University of Otago Research Collaboration,
[NZ Playground Explorer](https://experience.arcgis.com/experience/88308e4d1802425dba7c82008cd28669).
The [ArcGIS item](https://www.arcgis.com/home/item.html?id=a9f4b73982b549358b96acba81df8380)
has no stated reuse licence. Verify permission before reuse or redistribution,
including commercial use. We could not verify robots.txt for this host.
See [source notes](references/source-notes.md).
