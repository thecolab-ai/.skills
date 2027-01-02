---
name: act-free-preschool
description: "Find ACT Government partners for free three-year-old preschool in Canberra, Australia. Look up service names, listed regions and provider website links. No enrolment, vacancies, eligibility or fee calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "education"
  thecolab.source_owner: "ACT Government"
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
  thecolab.source_url: "https://www.act.gov.au/education-and-training/early-childhood-and-preschool/free-three-year-old-preschool/partner-providers-for-free-3-year-old-preschool"
  thecolab.allowed_domains: "www.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT free three-year-old preschool partners

Check the [ACT Government directory](https://www.act.gov.au/education-and-training/early-childhood-and-preschool/free-three-year-old-preschool/partner-providers-for-free-3-year-old-preschool)
from this directory with Python 3.10+ and network access. The site can
refuse connections outside Australia, including some home networks. Use
an Australian connection if blocked.

```bash
python3 scripts/cli.py --name "Galileo Early Learning Spanish"
python3 scripts/cli.py --region central-north --json
python3 scripts/cli.py --region woden --name Coombs
python3 scripts/cli.py --json
```

Names match case-insensitive text within the published service name. Region
codes are `belconnen`, `central-south`, `central-north`, `gungahlin`,
`tuggeranong` and `woden` (Woden, Weston Creek and Molonglo). Published region
headings work too. Use "Central Canberra" for both sections or "Central Canberra
North" for North only. Combine both filters or omit them for all partner listings.

- Report each service name, region, subsection if present and provider link.
  Listings count separately under each heading. They do not measure unique
  centres. Provider links are returned without advertising parameters and
  are never visited. Some are HTTP or point to a provider's general site.
- Give the directory link, ACT update time (`latest_data`, AEST or AEDT),
  UTC retrieval time, returned and total listings, and any skipped entries
  when partial. Inclusion does not confirm availability, eligibility or
  other fees. No match only describes readable entries.
- Exit 2 means invalid input or a verified filter miss, 3 missing time zone data,
  4 blocked, 5 unavailable and 6 changed data. Report warnings for listings over a year old.

© Australian Capital Territory. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
unless otherwise stated. Content extracted, filtered and reformatted.
[Copyright exclusions](https://www.act.gov.au/copyright) include third-party
material. MIT covers the code. See [source notes](references/source-notes.md).

ACT robots.txt asks for at least 20 seconds between requests to www.act.gov.au, including separate runs.

Report empty region lists from `meta.empty_regions` alongside partial results.
If all selected regions publish intact empty lists, the command exits 0.
A miss that could be explained by a skipped listing exits 6. A verified filter miss exits 2.
