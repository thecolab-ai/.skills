---
name: nz-lbp-decisions
description: "Look up New Zealand Building Practitioners Board complaint decisions about licensed building practitioners (LBPs) by CB complaint number. Return decision dates, citation and stage labels, licence classes, disciplinary grounds and penalty labels. No name search, identity lookup, licence status or legal conclusions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "property"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.lbp.govt.nz/complaints-and-past-decisions/past-complaint-decisions/search/"
  thecolab.allowed_domains: "www.lbp.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ licensed building practitioner complaint decisions

Look up one CB complaint number on the [Building Practitioners Board decision index](https://www.lbp.govt.nz/complaints-and-past-decisions/past-complaint-decisions/). This site refuses most cloud servers. Run it from a home connection.

```bash
python3 skills/nz-lbp-decisions/scripts/cli.py CB26816 --json
```

- Omit `--json` for text. Enter CB and four to six digits. Only exact complaint numbers with matching numbered BPB citations are supported. Exit 0 with no results needs the site's own "There are no results that match your search" notice beside the complaint number in the search box. Complaint status is then unknown. Mixed, paged, incomplete or unrecognised results fail closed with exit 6.
- Report all entries separately with citation, stage, class, decision date and every ground and penalty label. Preserve “not upheld” and draft qualifiers. A missing stage means unspecified. The index may repeat labels across stages. Never add penalties or infer findings, final outcomes or current licensing from these fields.
- Report the search URL and UTC retrieval time. Dates are NZ calendar dates. `latest_data` is the newest decision date returned. The index update date and any later proceedings are unknown.
- The index provides links to the decisions. Respect suppression directions. Do not reconstruct identities. This lookup omits names, licence numbers, regions, summaries and individual links that could identify people.
- Credit the Ministry of Business, Innovation and Employment, Licensed Building Practitioners website, © Crown copyright. [Copyright and disclaimer](https://www.lbp.govt.nz/about-us/copyright/) permits reuse with source and copyright acknowledgement, excluding linked and third-party material.

See [source notes](references/source-notes.md) for parsing and checks.
