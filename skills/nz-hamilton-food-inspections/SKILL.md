---
name: nz-hamilton-food-inspections
description: "Look up when a Hamilton, New Zealand café, restaurant, takeaway, dairy, caterer or other registered food business was last inspected or audited by the city council, and the exact result recorded, with its earlier audits. Use for \"when was this Hamilton takeaway last audited?\", \"did this café pass its food audit?\" or whether a food registration is active, by trading name. Does not cover food safety grades or ratings, whether a place is safe to eat at, addresses, menus or opening hours, liquor licences, businesses audited by MPI or a private verifier, or places outside Hamilton City."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "council"
  thecolab.source_owner: "Hamilton City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services1.arcgis.com/R6s0QqCMQdwKY6yp/arcgis/rest/services/Food_Premise_Verification/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hamilton food inspections

`scripts/cli.py` joins two Hamilton City Council open data tables:
[food premises](https://www.arcgis.com/home/item.html?id=3cba290b4e7e457e83830a46c4051c92) and
[verifications](https://www.arcgis.com/home/item.html?id=a570cb2be81c4c3a9f058d14eb045b0e).

```bash
python3 scripts/cli.py find "Thai Classic"
python3 scripts/cli.py find "pizza" --registration active --limit 5 --json
python3 scripts/cli.py history 272.1900.00001420.001
python3 scripts/cli.py history 272.1900.00001420.001 --all --json
```

- `find` searches trading names, active registrations first, and gives each one's latest completed
  inspection or audit.
- `history` takes the `account_number` from `find` and lists that registration's completed inspections
  and audits, newest first. `--all` adds paperwork such as applications and appointment letters.
  A "Regist. Authority Intervention" is listed, but the data does not say why it was made.
- `--registration` is `active`, `inactive` or `suspended`. An unknown value is an error.

## Answering

- Quote `result` exactly, with `action` and `inspected_date`. Only results that begin "Audit -" state
  how an audit went. "Food Premise Task Complete" and "* Completed" mean only that the task was closed.
- **Give no safety verdict and no grade.** One past result does not show how a kitchen is today.
- A `Complaint` action means the council looked into a complaint. It does not mean the complaint was
  right.
- One business can have several registrations: a branch each, or a new one after a change of owner. Show
  the choices when more than one name fits, and do not pass an old owner's result to a new one.
- No match does not mean unregistered, and an old latest date does not mean unchecked since. National
  chains and others may be audited by MPI or a private verifier. Pass on the warning about it.
- Some home businesses trade under a person's name. Use this to look up a business, not a person.
- Before anyone acts on or publishes an unacceptable result, have it checked with the council.

Data is CC BY 4.0, credit Hamilton City Council. It asks for this statement: "This work is derived
entirely or in part from Hamilton City Council data; the provided information may be updated at any
time, and may at times be out of date, inaccurate, and/or incomplete." This is a derivative, not the
authoritative source. Read [source notes](references/source-notes.md) before changing the parser. Tests:
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
