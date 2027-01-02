---
name: nz-school-attendance
description: "Look up New Zealand school attendance by region and term, including regular attendance over 90%, numbers of students in attendance bands and justified or unjustified half-day absence rates. No individual school or student data."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education via Figure.NZ"
  thecolab.source_type: "mixed"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://figure.nz/table/aA9sVAqNXF9YCW5j"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ school attendance

Read the Ministry of Education’s regional school attendance data
[via Figure.NZ](https://figure.nz/table/aA9sVAqNXF9YCW5j). Run from this skill folder.

```bash
python3 scripts/cli.py --region "New Zealand"
python3 scripts/cli.py --year 2025 --term 3 --region Marlborough --json
python3 scripts/cli.py --region "Manawatū–Whanganui Region" --json
```

- Omit the region for all areas including the national total. Match a
  full region name or code, ignoring case, punctuation and macrons. NZ
  selects New Zealand. Both Manawatū-Whanganui and Manawatu-Wanganui
  work with or without “Region”. Keep the code with the name.
  Figure.NZ labels “Area Outside Region” Chatham
  Islands. The Ministry workbook only specifies the broader code.
- Supply year and term (1–4) together or get the latest term in the file.
  Cite the selected term, release month (`meta.latest_data`, NZ local),
  retrieval time in UTC and source URL. Later data may exist elsewhere.
- Use each published unit. Regular attendance is more than 90% of the term.
  Half-day percentages measure time, whereas attendance bands describe
  students. Participation can change and percentages are rounded. Disclose
  `partial` results, unknowns in the selection and any `skipped` CSV row
  numbers across the file. Do not combine national and regional totals.
- The [table](https://figure.nz/table/aA9sVAqNXF9YCW5j) specifies
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit Ministry
  of Education and Figure.NZ, identify filtering and grouping, and avoid
  misrepresentation under [Figure.NZ terms](https://figure.nz/get-involved/our-terms).
  Use for accessible NZ data. Figure.NZ robots.txt asks for at least five seconds between requests, including across calls.

See [source notes](references/source-notes.md) for coverage and errors.

A header alone exits 6 unless the release also declares zero data points.
In that case the release term returns an empty partial result with attendance unknown.
A region miss exits 2 on a complete release or 6 if rows were skipped.
