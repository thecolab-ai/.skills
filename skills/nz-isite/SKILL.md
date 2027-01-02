---
name: nz-isite
description: "Look up New Zealand isite and DOC visitor information centre addresses, phone numbers and published opening hours, including holiday notes. Search Tourism New Zealand’s partial listing index by place or centre slug. No open-now checks, bookings or email lookup."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Tourism New Zealand"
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
  thecolab.source_url: "https://www.isite.nz/find-an-isite"
  thecolab.allowed_domains: "www.isite.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ visitor information centres

Search the [isite directory](https://www.isite.nz/find-an-isite) listing
URLs, then pass the exact slug from a result to `get`.

```bash
python3 skills/nz-isite/scripts/cli.py list Auckland --json
python3 skills/nz-isite/scripts/cli.py get auckland-isite-visitor-information-centre
python3 skills/nz-isite/scripts/cli.py get doc-aoraki-mt-cook-national-park-visitor-centre --json
```

- Omit the query to list all indexed URLs. Matching ignores case and macrons
  and treats spaces as hyphens. It searches URL fragments only. A missing
  match does not establish that a centre has closed or that a town has none.
- `meta.total` counts listings in the sitemap or one requested detail page.
  `paging_complete` refers only to the retrieved source. National coverage
  is partial. Cite the detail page and retain any seasonal and holiday notes.
- Hours are the centre's published local times (Pacific/Auckland, NZST or NZDT).
  Null means unknown. Exceptions may also appear in free text. Do not infer
  live availability. The source gives no update date. Retrieval time is UTC.
- Tourism New Zealand or its licensors hold copyright. The linked
  [terms of use](https://www.newzealand.com/int/utilities/terms-of-use/)
  restrict copying, modification, redistribution and commercial use without
  permission except where expressly allowed. See the site's
  [privacy page](https://www.isite.nz/about-us/privacy) and
  `references/source-notes.md` for context. No licence to republish is assumed.
