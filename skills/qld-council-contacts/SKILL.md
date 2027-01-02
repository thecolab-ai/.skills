---
name: qld-council-contacts
description: "Look up a Queensland, Australia council's public phone, email, website, office and postal address by council name or directory code. Search the state local government directory. Excludes staff contacts, opening hours and address-to-council matching."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "government"
  thecolab.source_owner: "Queensland Government"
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
  thecolab.source_url: "https://www.dlgwv.qld.gov.au/local-government/for-the-community/local-government-directory/search-the-local-government-directory"
  thecolab.allowed_domains: "www.dlgwv.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland council contacts

Run from the skill folder. Some cloud requests receive HTTP 403. This site
can refuse cloud servers. Run it from a home connection if blocked.

```bash
python3 scripts/cli.py --search Torres
python3 scripts/cli.py --council Brisbane
python3 scripts/cli.py --council 250 --json
```

- Search all names by case-insensitive substring. All matches and directory
  codes are shown together. The 78 entries include Weipa Town alongside
  the 77 councils. Use the directory's own codes, which differ from ABS IDs.
- Use `--council` with a unique substring or exact code to fetch one
  organisation's general contacts. Blank fields appear as unknown or JSON
  null. A missing email does not establish that the council lacks one.
- Preserve the physical and postal address labels. The update date belongs
  to the directory page. The currency of each phone or address is unknown.
  See `references/source-notes.md` for completeness and freshness checks.

[Queensland Local Government Directory](https://www.dlgwv.qld.gov.au/local-government/for-the-community/local-government-directory/search-the-local-government-directory),
© State of Queensland, [CC BY 4.0 unless otherwise noted](https://www.qld.gov.au/legal/copyright).
Credit the State and link the directory when reusing these selected and
reformatted fields. The licence excludes material such as government logos.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
