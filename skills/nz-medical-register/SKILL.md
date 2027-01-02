---
name: nz-medical-register
description: "Search New Zealand’s Medical Council (MCNZ) public registers for a doctor or physician associate by name. Read displayed practising status, certificate expiry, location, speciality and profile links. First page only. No identity verification, disciplinary history or fitness assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Medical Council of New Zealand"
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
  thecolab.source_url: "https://www.mcnz.org.nz/registration/registers-of-doctors-and-physician-associates/"
  thecolab.allowed_domains: "www.mcnz.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Medical Council register search

Use the [public registers](https://www.mcnz.org.nz/registration/registers-of-doctors-and-physician-associates/) for a specific practitioner. Run from the repository root with Python 3.10+. The examples use word fragments.

```bash
python3 skills/nz-medical-register/scripts/cli.py "feather" --json
python3 skills/nz-medical-register/scripts/cli.py "brook"
```

- Search with the person's name, without titles. The Council can return approximate matches. Preserve the spelling and punctuation of the search. A notice flags names that lack the search substring in that order after ignoring case, accents, quotes and dash variants. The full first page stays in Council order. Never identify someone by name alone. Check details with the user when multiple entries fit.
- Quote the Council's status and register update date together. Include the profile URL. Keep Inactive and Suspended as displayed. Certificate expiry is a separate calendar date, sometimes absent or in the past. Neither a search result nor a date establishes identity, scope, restrictions or fitness to practise. Refer to the profile for conditions.
- Report the returned count and total. This reads the first page only (up to 20 results). If `paging_complete` is false, narrow the name or use the site. No match leaves registration unknown. Locations can be unavailable and a practitioner may have no registered speciality.
- Include the `skipped_count` and `skipped` names when cards could not be verified. `partial` covers both skipped cards and later pages. `paging_complete` describes pagination alone.
- Retrieval time is UTC. The CLI rejects future updates and warns on updates over seven NZ calendar days old as a local freshness check. See [source notes](references/source-notes.md).

## Access

[Council access guidance](https://www.mcnz.org.nz/registration/registers-of-doctors-and-physician-associates/applying-for-access-to-the-medical-register/) distinguishes public individual searches from full register access by application. It allows self-automation and requires permission to offer automated register access as a service. Use locally for individual lookups. No open reuse licence was identified. The search term appears in the URL. Avoid sharing personal search logs.

[Robots.txt](https://www.mcnz.org.nz/robots.txt) disallows automated access to individual doctor profile paths. Check that your use is allowed. The CLI only links to profiles and never fetches them.

A confirmed empty search succeeds (exit 0) with an empty results list. Registration status remains unknown.
