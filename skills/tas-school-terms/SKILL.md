---
name: tas-school-terms
description: "Look up government school term dates and holidays in Tasmania, Australia. Includes published professional learning days by school years and region, teacher dates and college exceptions. No individual school calendars or public holidays."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "education"
  thecolab.source_owner: "Department for Education, Children and Young People"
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
  thecolab.source_url: "https://www.decyp.tas.gov.au/learning/term-dates/"
  thecolab.allowed_domains: "www.decyp.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmanian government school terms and holidays

Use the [department calendar](https://www.decyp.tas.gov.au/learning/term-dates/) for published student terms, the three intervening breaks, teacher dates, college exceptions and professional learning days. Omit the year to see every calendar on the page.

```bash
python3 skills/tas-school-terms/scripts/cli.py --json
python3 skills/tas-school-terms/scripts/cli.py --year 2027
```

Report dates with their school year in Tasmania local time (Australia/Hobart). Keep learning days alongside term dates, preserving the affected school years and region. Students in the specified groups do not attend on those days, which can include a term boundary. Null means no table published for that year, with dates unknown. College finish dates can depend on exams. Do not infer attendance, public holidays, summer break dates or individual school schedules.

With `--json`, read `results` and `meta` for the published years, counts, paging flag, page modification timestamp (`latest_data`), publisher, URL and UTC retrieval time. See [source notes](references/source-notes.md).

Credit Government of Tasmania, Department for Education, Children and Young People with the access date. This is a reformatted extract under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), including commercial reuse with attribution. The [copyright notice](https://www.decyp.tas.gov.au/about-us/using-this-website/copyright-and-disclaimer/) excludes logos, trade marks and other identified material. Third-party sites have their own terms.
