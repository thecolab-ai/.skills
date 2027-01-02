---
name: nt-schools
description: "Look up Northern Territory Schools Directory entries by school name, address text or region, with sector, preschool and school stages, FaFT and NTG remoteness labels. No catchments, enrolment or individual staff details."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "education"
  thecolab.source_owner: "Northern Territory Department of Education and Training"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://directory.ntschools.net/"
  thecolab.allowed_domains: "directory.ntschools.net,education.nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT Schools Directory

Read the [directory](https://directory.ntschools.net/) via its
[public CSV download](https://directory.ntschools.net/api/School/GetPublicSchoolListAsCsv).
A cloud request timed out. Use a home connection if necessary.

```bash
python3 scripts/cli.py --name "Canteen Creek"
python3 scripts/cli.py --region Central --name "Alice Springs" --json
python3 scripts/cli.py --address 0820 --json
python3 scripts/cli.py --stage faft --sector government --json
```

Name and physical address are separate case-insensitive substring searches.
Names accept St. for the word St and Preschool for Pre School.
Use `--name "St."` for the abbreviation and `--name st` for any
occurrence of those letters. Addresses also
match Rd, St, Ave and Dr against their full forms. Addresses can omit
postcodes or street details. An address match is textual,
including digits anywhere. Combine filters or omit all for the public list.
Regions are Barkly, Big Rivers, Central, Darwin, East Arnhem and Top End.
Region searches exclude entries lacking a region. The file mixes schools,
preschools, campuses and other services. Count entries, not distinct schools.

- Use `--stage` with faft, preschool, primary, middle or senior to select
  entries marked Yes. A name search for preschool checks the name only.
  Use `--sector` with government, independent, christian or catholic
  for an exact directory sector match.
- Report `published_flags` exactly as listed for FaFT (Families as First Teachers),
  preschool, primary, middle and senior. Some entries named Pre School have all
  flags set to No. Flags do not establish which programmes or grades are offered.
- Sector, region, physical address and NTG remote definition use null for
  missing or n/a values. Do not infer a sector or remoteness from an address.
- Cite the source URL and UTC retrieval time. The export has no as-of date.
  Currency and coverage are unknown. This lookup omits staff and contact fields.

JSON returns `meta` with total and matched entries, unassigned region count and
single-file completion, plus `results`. Exit 2 means invalid input or no match,
4 blocked or throttled, 5 network failure and 6 changed or suspect data.
See [source notes](references/source-notes.md) for parsing and access details.

The [department terms](https://education.nt.gov.au/about/copyright-and-terms-of-use)
allow commercial reuse of covered website material under CC BY 4.0, excluding
logos, protected marks and third-party material. The separate directory CSV
does not state a licence. Confirm coverage before reuse. This lookup selects
and reformats fields. © Northern Territory of Australia (Department of Education
and Training) 2024.

Report `meta.skipped_count` and `meta.skipped_records` for unreadable
lines. Names are included when the columns can be identified. Counts
cover readable entries.

An exact header with a final newline and no records returns a partial empty
listing. Report coverage as unknown. A search that could have missed a skipped
row exits 6.
