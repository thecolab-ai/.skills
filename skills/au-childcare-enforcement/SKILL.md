---
name: au-childcare-enforcement
description: "Look up Australian child care services or providers on the Department of Education’s Family Assistance Law enforcement action register, including published sanctions and dates. No current status, identity checks, quality ratings or state registers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Australian Government Department of Education"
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
  thecolab.source_url: "https://www.education.gov.au/early-childhood/providers/compliance-and-enforcement/enforcement-action-register"
  thecolab.allowed_domains: "www.education.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian child care enforcement action register

Read the Department of Education’s [published register](https://www.education.gov.au/early-childhood/providers/compliance-and-enforcement/enforcement-action-register)
for Family Assistance Law entries. The department may publish selected
actions in the public interest. It describes the page as covering the last
12 months. Some effective dates are older. Archives and separate state
or territory regulatory actions are outside scope.

Run from this directory with Python 3.10+, time zone data and internet
access. Searches are local after one public page fetch.

```bash
python3 scripts/cli.py --name "Early Learning" --location "Elizabeth Park"
python3 scripts/cli.py --location "Punchbowl" --json
python3 scripts/cli.py --sanction "Conditions on approval under section 195F" --json
python3 scripts/cli.py --json
```

- Use case-insensitive text fragments. Name searches both heading and
  provider. A full state name or code matches only an explicit state
  in Location, including a standalone state. Other locations match
  fragments. A missing state stays unknown. For a substring search
  even inside suburb names, use `--location-contains NT` instead of
  `--location NT`. The former also finds Belmont. Use `--sanction` for the
  full published Type of sanction label. Unlabelled entries cannot match
  this filter. All supplied filters must match.
- Quote the heading, provider, location, sanction wording, dates and
  grounds or charge details together. Preserve distinctions such as
  “Without Conviction”. Keep repeated entries separate. Null or omitted
  fields are unknown. Dates are calendar dates as printed.
- Never infer identity, current restrictions, an offence, safety or
  compliance from a match or absence. An end date alone cannot establish
  current status. Cite the register link, its last update, UTC retrieval
  time and returned versus total entries. Disclose skipped entry numbers
  if partial. Those entries are unknown even in a filtered search.

Credit Australian Government Department of Education, © Commonwealth
of Australia. [CC BY 4.0 with exclusions](https://www.education.gov.au/using-site/copyright)
applies to covered material. Exclusions include third-party content,
logos, the Commonwealth Coat of Arms, trade marks, images, photographs
and material marked otherwise. Data and fixtures are selected and
reformatted. [Terms of use](https://www.education.gov.au/using-site/terms-use)
prohibit selling or modifying the site and framing or reformatting its
materials on another website. MIT covers the code.
See [source notes](references/source-notes.md).

A verified empty listing returns exit 0. Exit 2 still covers a filter miss on a populated list.
