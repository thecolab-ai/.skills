---
name: nz-local-school-leaver-destinations
description: "What school leavers from a New Zealand district, city, region or Auckland local board do in their first year after school: how many start a degree, a certificate or diploma, go to university, polytechnic, wānanga, a private provider or industry training, or do not enrol in tertiary study. Yearly since 2015. Use for questions such as how many Timaru school leavers go to university, or what share of Northland leavers do no further study. Not for a named school, NCEA or school-leaving results, jobs, which university they went to, or whether they finished the course."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Ministry of Education, via Figure.NZ"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://figure.nz/table/hO8mysjpvPKaETRX"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ local school leaver destinations

Counts and percentages of school leavers by what they enrolled in during the year
after they left, by the area of their last school. From a Ministry of Education
workbook. Python standard library only; no key.

```bash
python3 skills/nz-local-school-leaver-destinations/scripts/cli.py level --area Timaru --json
python3 skills/nz-local-school-leaver-destinations/scripts/cli.py level --area Manurewa --from 2015 --json
python3 skills/nz-local-school-leaver-destinations/scripts/cli.py level --each regions --json
python3 skills/nz-local-school-leaver-destinations/scripts/cli.py provider --area "Northland" --json
python3 skills/nz-local-school-leaver-destinations/scripts/cli.py areas
```

- `level` splits all leavers by the highest level they enrolled in: bachelor's
  degree or above, certificates and diplomas at levels 3 to 7, certificates at
  levels 1 and 2, or not enrolled.
- `provider` gives those who enrolled by where: university, polytechnic, wānanga,
  private training establishment, or industry training.
- `--area` takes a district or city, an Auckland local board, or a region;
  default New Zealand. A name that is both a city or district and a region (Wellington,
  Gisborne, Waikato) must be given in full: `Wellington City` or `Wellington Region`.
- `--each councils`, `local-boards` or `regions` lists every area of that kind;
  `areas` lists the names.
- **`--year` is the year after leaving**: 2025 is people who left school in 2024 and
  what they did in 2025. Each record has both years. Default is the latest; use
  `--year`, or `--from` and `--to`. `provider` starts in 2016, `level` in 2015.

## Read the figures correctly

- The area is where the last school was, not where the person lives or studies.
  Someone who left a Timaru school and studies in Dunedin counts for Timaru.
- **Not enrolled does not mean out of work.** They may have a job, be overseas,
  or start study later. The source does not say.
- Enrolled means enrolled at some time in the year. It does not mean they
  finished, or are full-time.
- Percentages are of all leavers from the area, in both commands.
- Some districts have very few leavers because their schools are few (Carterton
  had 8). Give the number beside the percentage; `meta.notes` says when a group
  is under 30.
- `Not Applicable` is Te Kura, home schooling, and schools with campuses in more
  than one region. It is in the national total and in no area.

## Answers

JSON is `{meta, results}`. `meta` has the table's address, the workbook address,
the release month, the year of the data, the retrieval time (UTC), the licence,
and `warnings`. `edition_confirmed: false` with a warning means the search on
Figure.NZ could not settle which edition is newest. `partial: true` with
`skipped` means odd cells were left out. An unknown or ambiguous area, or a year
that is not published, is an error (exit 2) that lists the choices.

Each run makes two requests, five seconds apart (the site's crawl delay).

Credit "Ministry of Education, via Figure.NZ" (CC BY 4.0). See
[references/source-notes.md](references/source-notes.md) for the source and its
limits. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.
