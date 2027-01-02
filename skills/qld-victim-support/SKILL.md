---
name: qld-victim-support
description: "Find listed support services for victims of crime in Queensland, Australia by region, category, provider, audience or support type. Returns directory contacts and descriptions. No triage, recommendations, referrals or live availability."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Queensland Department of Youth Justice and Victim Support"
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
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/list-of-victim-support-services"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland victim support directory

Use Python 3.10+ and internet access from this folder. Filters run locally
on the [public CSV](https://www.data.qld.gov.au/dataset/list-of-victim-support-services).
Use directory terms only. Keep personal names and case details out of queries.

```bash
python3 scripts/cli.py --name "Laurel Place"
python3 scripts/cli.py --region "Greater Brisbane" --category legal --audience disability --json
python3 scripts/cli.py --support "non-violent property crime"
```

- Combine case-insensitive filters. Name, category, audience and support
  match fragments within their own fields. Omit filters for the full file.
- `--region` matches a whole tag in **either** Service region or Search
  region. Keep these lists separate and mention differences. A regional
  match does not establish coverage. For example, North Queensland and
  Far North Queensland are separate labels. Statewide and Nationwide
  listings can lack a local tag. Omit the region filter for broader results.
- Report the service name, description, published contact fields and tags.
  Blank or missing tags and contacts are unknown. An absent audience tag
  says nothing about eligibility. No ranking, triage, referrals or checks
  of availability or whether contacts work.
- Cite the department, dataset URL, CSV modification date, UTC retrieval,
  totals, skipped rows, unknown fields and stale warnings. The
  [Queensland Government finder](https://www.qld.gov.au/justice/victims-of-crime/find-a-support-service)
  presents this directory.

Queensland Department of Youth Justice and Victim Support publishes the
directory under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Credit the department and identify filtering and tag splitting.
[robots.txt](https://www.data.qld.gov.au/robots.txt) disallows automated
access to the API path. Check that your use is allowed.
See [source notes](references/source-notes.md).

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
