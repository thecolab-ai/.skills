---
name: nz-invasive-species
description: "Which introduced plants, animals, fungi and seaweeds are recorded in New Zealand, which does the national checklist label invasive, and do they live on land, in freshwater or in the sea? Look up one species by scientific or common name (gorse, stoat, didymo, koi carp) or list by habitat or group, such as invasive freshwater plants. Uses the GRIIS New Zealand checklist of about 830 species. Does not give legal pest status, control methods, sighting locations, or native species' threat status (use nz-species)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "IUCN SSC Invasive Species Specialist Group (GRIIS) via GBIF"
  thecolab.source_type: "mixed"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://cloud.gbif.org/griis/resource?r=griis-new-zealand"
  thecolab.allowed_domains: "cloud.gbif.org,api.gbif.org"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ invasive species checklist

Downloads the [GRIIS New Zealand checklist](https://cloud.gbif.org/griis/resource?r=griis-new-zealand) live. Run from this skill folder.

```bash
python3 scripts/cli.py search gorse --json
python3 scripts/cli.py search "Mustela erminea" --json
python3 scripts/cli.py list --label invasive --habitat freshwater --json
python3 scripts/cli.py list --taxon birds --label invasive
python3 scripts/cli.py list --taxon Poaceae --limit 100 --offset 0
python3 scripts/cli.py summary
```

- `--label` is `invasive`, `unlabelled` or `any`. `--habitat` is `terrestrial`, `freshwater`, `marine`, `brackish` or `host`. `--taxon` takes plants, animals, fungi, birds, mammals, fish, insects, frogs, reptiles, molluscs, crustaceans, conifers, or any kingdom, phylum, class, order or family name. Unknown values are errors.
- 50 records are returned by default. Follow `meta.next_offset` for the rest, or raise `--limit` (up to 1000).

## Reading the answer

- `invasive_label` is either `invasive` or null. **Null means the checklist gives no label. It is not "not invasive".**
- Not on the checklist does not mean harmless, absent or native. Say it is not listed.
- This is a scientific checklist, not law. `remarks` repeats what the authors noted about Unwanted Organism or National Pest Plant Accord status. For legal status, send the user to MPI's registers and the regional council's pest plan.
- The checklist has no common names. `search` finds them through GBIF, which reuses one name for several species. `matched_on` shows how each row was found, so give the scientific name. "Kiwi", for example, finds kiwifruit.
- Keep `name_status`: `SYNONYM` and `DOUBTFUL` names are listed as published, with `accepted_name` beside them.
- `latest_data` is the release date and `checklist_version` the release. `record_year` is the year given for that record.
- `meta.partial` true means records were skipped or the common-name lookup was incomplete. Pass on `meta.warnings`.

Exit codes: 2 bad input, 4 blocked, 5 source down, 6 download changed.

Licence: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Give `meta.citation` and DOI 10.48580/d3255. Details in [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` and `scripts/smoke_test.py`.
