---
name: nsw-public-preschools
description: "Find NSW, Australia public preschools by school or preschool name, including distance education, department listing groups and school website links. No vacancies, enrolment eligibility, private services or proposed openings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "education"
  thecolab.source_owner: "NSW Department of Education"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://education.nsw.gov.au/teaching-and-learning/curriculum/early-learning/public-preschools/list-of-public-preschools"
  thecolab.allowed_domains: "education.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW public preschools

Search the [NSW Department of Education directory](https://education.nsw.gov.au/teaching-and-learning/curriculum/early-learning/public-preschools/list-of-public-preschools)
for the year before Kindergarten. Use the published name, group heading
and link. A listing cannot confirm enrolment, eligibility, vacancies or a
future opening. The statewide distance education program link is shared
by its listed services. School links are supplied as directory references
and are not visited.

Run from this directory with Python 3.10+, time zone data and internet access.

```bash
python3 scripts/cli.py --name Dubbo
python3 scripts/cli.py --group distance --json
python3 scripts/cli.py --json
```

Name matches part of a school or preschool label, ignoring case.
For in-person entries you can append “Public School”, “preschool” or
“public preschool” to the full school label, as in `Dubbo West Public School`.
Quote the directory label exactly as returned. When present, `meta.enrolment_url`
links to the department’s general enrolment information.
Combine a name with a group or omit both filters for all listings. Use the department’s
categories without inferring anything about children or families.

- `designated` selects preschools designated specifically for Aboriginal children.
- `community` selects preschools established to service communities with high numbers of Aboriginal children.
- `other` selects the remaining in-person directory section.
- `distance` selects distance education services.

Include the directory URL, its update date, UTC retrieval time and
returned versus total listings. When partial, name skipped listings
and treat those results as unknown. See [source notes](references/source-notes.md).

Credit © State of New South Wales (Department of Education), 2023.
[Department copyright](https://education.nsw.gov.au/rights-and-accountability/copyright)
provides [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) for
covered material including commercial use. Exclusions apply, including
third-party content. Linked sites have their own terms. Listings and
fixtures are selected and reformatted. MIT applies to the code.

An empty directory section exits 6. A filter miss exits 2, or 6 if skipped entries could match.
