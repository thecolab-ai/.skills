---
name: nz-local-early-learning-participation
description: "How many children's enrolments early childhood education (ECE) services have in a New Zealand district, city, region or Auckland local board, for each June census from 2000: daycare, kindergarten, playcentre, kōhanga reo and home-based care together. Use for questions such as how many ECE enrolments Timaru has, or how early learning numbers in Manurewa have changed. Not for a named service, its ERO reports or spaces, fees or subsidies, school rolls, participation rates, or counts by age, ethnicity or service type."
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
  thecolab.source_url: "https://figure.nz/table/C5OJ2c9d1z9KuIP1"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ local early learning participation

Counts from the Ministry of Education's yearly census of licensed early
childhood education (ECE) services, by the area the service is in. Python
standard library only; no key.

```bash
python3 skills/nz-local-early-learning-participation/scripts/cli.py enrolments --area Timaru --json
python3 skills/nz-local-early-learning-participation/scripts/cli.py enrolments --area Manurewa --from 2014 --json
python3 skills/nz-local-early-learning-participation/scripts/cli.py enrolments --area "Otago Region" --json
python3 skills/nz-local-early-learning-participation/scripts/cli.py enrolments --each local-boards --json
python3 skills/nz-local-early-learning-participation/scripts/cli.py areas
```

- `--area` takes a district or city, an Auckland local board, or a region;
  default New Zealand. A name that is both a district and a region (Gisborne,
  Waikato, Wellington) must be given in full: `Gisborne District` or `Gisborne Region`.
- `--each councils`, `local-boards` or `regions` lists every area of that kind.
- `areas` lists the names.
- Default is the latest census; use `--year`, or `--from` and `--to`.

## Read the figures correctly

- **These are enrolments, not children.** A child enrolled at two services is
  counted twice, so the count is higher than the number of children. It is not a
  participation rate either.
- The count is for one census week, usually the last week of June.
- **Do not compare 2014 and later with 2013 and earlier.** From 2014 services that
  file online count children who attended in the week; before that all reported
  enrolments whether or not the child came. The Ministry says not to compare
  them. An answer that spans both carries a warning.
- The share filing online grew from about 40 percent of services in 2014 to 90 percent
  in 2022, so changes between those years are partly a change in counting.
- The area is where the service is, not where the child lives. Home-based care is
  counted at the provider's office, which can be in another district.
- All years use today's boundaries. Local boards add up to Auckland.
- A few services with a confidential address, and Te Kura, are under
  `Not applicable / Unknown`.
- Playgroups, casual education and hospital services are not in the count.

## Answers

JSON is `{meta, results}`. `meta` has the table's address, the workbook address,
the release month, the census month, the retrieval time (UTC), the licence, and
`warnings`. `edition_confirmed: false` with a warning means the search on
Figure.NZ could not settle which edition is newest. `partial: true` with
`skipped` means odd cells were left out. An unknown or ambiguous area, or a year
that is not published, is an error (exit 2) that lists the choices.

Each run makes two requests, five seconds apart (the site's crawl delay).

Credit "Ministry of Education, via Figure.NZ" (CC BY 4.0). See
[references/source-notes.md](references/source-notes.md) for the source and its
limits. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.
