---
name: qld-builder-licences
description: "Queensland, Australia builder and trade licence classes by QBCC number or licensee name. Returns grades and financial categories from a register that includes suspended licences. Current licence status is unknown."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Queensland Building and Construction Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.qld.gov.au/api/3/action/package_show?id=qbcc-licensed-contractors-register"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland builder and trade licences

Find public classes and financial categories in the [QBCC Licensed Contractors Register](https://www.data.qld.gov.au/dataset/qbcc-licensed-contractors-register). Search by exact number or full-text licensee name keywords.

**The register includes active and suspended licences.** It contains no field distinguishing them. Report current status as unknown (`licence_status` is null), even for an exact match. An absent row cannot establish cancellation. QBCC directs users to its individual licence search for current details.

```bash
python3 skills/qld-builder-licences/scripts/cli.py --number 15008426 --limit 2
python3 skills/qld-builder-licences/scripts/cli.py --number 15008426 --offset 2 --limit 2 --json
python3 skills/qld-builder-licences/scripts/cli.py --name "Doctor Air Conditioning" --json
```

- Keep the published grade, class and financial category with each licence number. A single number can have multiple rows. Null fields mean unknown. Avoid inferring monetary limits or permission to do work.
- Report total class rows and rows returned. Use `meta.next_offset` with the same filters until null. The default limit is 10 (1–50). A last page can still be partial. Restart if the resource changes.
- Quote the CSV modification timestamp (source zone unspecified), UTC retrieval time and source link. Invalid query, no match or past-end offset exits 2. Access and network failures exit 4 or 5. Changed, incomplete or stale data exits 6.

Credit Queensland Building and Construction Commission under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI selects register fields and omits business addresses. robots.txt disallows automated access to this path; check that your use is allowed. See [source notes](references/source-notes.md).
