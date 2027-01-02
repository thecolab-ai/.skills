---
name: nz-council-contacts
description: "Look up public phone numbers, street and postal addresses, website and contact links in New Zealand council directory entries on Govt.nz. Includes dated listings. No staff, address-to-council lookup or guarantee of current details."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Govt.nz (Public Service Commission)"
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
  thecolab.source_url: "https://www.govt.nz/organisations/"
  thecolab.allowed_domains: "www.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ council contact directory

Read a dated [Govt.nz A-Z](https://www.govt.nz/organisations/) listing.
This site refuses some cloud servers. Use a New Zealand home connection if blocked.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py "Environment Canterbury"
python3 scripts/cli.py "Queenstown Lakes" --json
```

- Omit the council name for the 78 names, profile URLs and directory aliases.
  Try `ECan` or `QLDC`. Exact council names take priority, then exact
  aliases, then a unique part of a council name. Case, punctuation and
  macrons are optional. If several councils match, use a full listed name.
- Report `skipped_count` and `skipped` for a partial index. Directory
  aliases may be historical and do not establish current boundaries.
- Report the directory **page update date** and warning with each answer. Some entries are years old. Present contact details and link validity are unknown. This is unsuitable for urgent contacts.
- Keep freephone and phone separate. Give street and postal addresses as labelled. Never infer a missing contact or the council serving a property. No managers or elected members are returned.
- JSON gives the entry in `results`, with optional email, freephone, fax and `contactpage` link. `meta.total` counts returned rows and `indexed` counts directory councils. Cite `source_url`, `latest_data` (NZ page date) and `retrieved_at` (UTC).

Credit the New Zealand Crown and Govt.nz. The [copyright notice](https://www.govt.nz/about/the-govt-nz-website/using-this-website/copyright-and-attribution/)
licenses content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
unless otherwise stated. Exceptions include logos, emblems and third-party material.
Contacts are extracted and reformatted. See [terms of use](https://www.govt.nz/about/the-govt-nz-website/using-this-website/terms-of-use/)
and [source notes](references/source-notes.md).

Govt.nz returned HTTP 404 for robots.txt, so no crawler rules were available.
