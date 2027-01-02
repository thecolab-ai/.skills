---
name: nz-species
description: "Look up how threatened a New Zealand plant, animal or fungus is, how its official status has changed, which species are in a threat category, and which species have been recorded near a place. Use for questions such as is the kea endangered, list the Nationally Critical birds, or what threatened birds are recorded near Arthur's Pass. Covers about 16,300 native taxa in the New Zealand Threat Classification System, plus public sighting counts from GBIF. Gives counts only, never sighting locations, and does not estimate population size from sightings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Department of Conservation (NZTCS) and GBIF"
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
  thecolab.source_url: "https://nztcs.org.nz/"
  thecolab.allowed_domains: "api.gbif.org,nztcs.org.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Species

## CLI

```bash
python3 skills/nz-species/scripts/cli.py status kea --json
python3 skills/nz-species/scripts/cli.py status "Petroica macrocephala" --json
python3 skills/nz-species/scripts/cli.py list --category nationally-critical --group birds --json
python3 skills/nz-species/scripts/cli.py near --lat -42.94 --lon 171.56 --radius-km 10 --group birds --category threatened --json
python3 skills/nz-species/scripts/cli.py reports --json
```

- `status NAME [--limit N]` - current threat status and every earlier assessment, read live. Takes a common, Māori or scientific name.
- `list --category CATEGORY [--group GROUP] [--limit N]` - all taxa in a category, such as `threatened`, `at-risk`, `nationally-critical` or `data-deficient`.
- `near --lat LAT --lon LON [--radius-km 5-100] [--group GROUP] [--category CATEGORY] [--since YEAR] [--open-licence] [--limit N]` - species recorded near a point since YEAR (default: the last five years), with counts and threat status.
- `reports` - the current NZTCS reports, their years, and how many taxa each covers.

All commands take `--json`. Unknown names, categories and groups are errors.

## Reading the results

- **Give the assessment year.** Each group is reassessed every few years; birds were last assessed in 2021, beetles in 2010.
- **Several statuses are normal.** NZTCS often assesses subspecies separately. Show them all; never pick one. In `near`, `category_match: "some subspecies only"` means the subspecies seen there may not be the threatened one.
- **`near` counts are not population counts.** They show where people looked. No record does not mean the species is absent.
- **Never give or guess a place for a threatened species.** Sources hide or blur many of them by about 27 km. Results carry counts only, circles under 5 km are refused, and `position_note` marks species whose every record is hidden or vague, which may not be inside the circle at all.
- **No NZTCS match is not "not threatened".** Those species are listed in `meta.no_nztcs_name_match`. Most are introduced or go by another name.
- Not covered: pest control, hunting rules, the IUCN Red List, or legal protection status.

## Where the data comes from

- `status` reads the New Zealand Threat Classification System (NZTCS) live. If NZTCS can't be reached (blocked, down or timed out), it says so in `checked` and `warnings`, and gives the status from the copy without history. If NZTCS answers but the reply can't be read, or doesn't show exactly one current assessment, that taxon gets no status: `status` is null, `checked` starts with `failed`, and a warning names it. If that happens to every taxon shown, the command stops with exit 6.
- `list`, `reports`, and the statuses in `near` use a copy of NZTCS's own export in `data/`, dated in `meta`. Each run compares its reports with NZTCS's current list. `matches_live_report_list: false` means part of it is out of date or could not be checked; use `status` for a live answer.
- Names are always looked up in that copy, because NZTCS has no name search this skill may use. "No taxon is named" means not in the copy, never that NZTCS has no such taxon. The error gives the copy's date and says if NZTCS's reports have changed since.
- Sightings come live from [GBIF](https://www.gbif.org/), which includes iNaturalist and eBird records.

## Terms

- NZTCS: [CC BY 4.0](https://nztcs.org.nz/content/COPYRIGHT). Attribute the Department of Conservation and say when the data was retrieved.
- GBIF: each record has its own licence, and many New Zealand records are **non-commercial** (CC BY-NC). `meta.records_by_licence` gives the split; `--open-licence` counts only CC0 and CC BY records. Cite GBIF.org.

## Resources

- CLI: `scripts/cli.py`; output helper: `scripts/provenance.py`
- Maintainer tool that refreshes the copy: `scripts/build_snapshot.py`
- `references/source-notes.md` - endpoints, the GET-only rule, and how to refresh the copy
