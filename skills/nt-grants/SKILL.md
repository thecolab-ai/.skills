---
name: nt-grants
description: "Search Northern Territory Government GrantsNT funding opportunities in Australia by program title or agency. Returns application times in Darwin, advertised caps where shown, and notice links. No eligibility decisions or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "government"
  thecolab.source_owner: "Northern Territory Government, GrantsNT"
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
  thecolab.source_url: "https://grantsnt.nt.gov.au/grants"
  thecolab.allowed_domains: "grantsnt.nt.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory grants

Look up public [GrantsNT notices](https://grantsnt.nt.gov.au/grants) including supplier,
training and applicant opportunities. Omit the filter for all listings. Search matches
part of a title or agency name, ignoring case, accents, quotes and dash style.

```sh
python3 scripts/cli.py --search "Gender Equity"
python3 scripts/cli.py --search "Global Trade Scheme" --json
```

- Report the application window in Darwin ACST (UTC+09:30 year-round) and any warnings.
  The directory can list expired or future rounds. Confirm dates and terms in the linked
  notice. No decision on availability or eligibility.
- `advertised_max_aud` gives the displayed upper amount in Australian dollars.
  Null means no verified advertised cap. It does not imply zero or unlimited funding.
- Keep `notice_type` and `categories` with the listing. Applicant and supplier
  notices for the same scheme can have different deadlines. `individual_flag`
  and `organisation_flag` report the directory's own yes/no fields. Null means
  unknown. Never infer personal eligibility from these flags.
- Metadata gives the directory URL, retrieval time in UTC, total before filtering,
  returned count, pages, completion and skipped notices. Directory update date unknown.
  If partial, report skipped entries. An incomplete page sequence is an error.
- Exit 2 means invalid input or no match in a populated list, 4 blocked or rate limited, 5 fetch failure,
  6 changed data or no verified match in partial results.

Uses only the site's public read-only search with a JSON request body. Filtering is local.
No sign-in, applications, enquiries or subscriptions.

## Rights

[GrantsNT](https://grantsnt.nt.gov.au/) states copyright © 2017 Northern Territory of
Australia, all rights reserved. Its [copyright, disclaimer and privacy link](https://grantsnt.nt.gov.au/Content/GrantsNT_Privacy_Statement.pdf)
leads to a privacy statement. No open reuse licence verified. Check permission for
redistribution or commercial use. See [source notes](references/source-notes.md).

A verified empty listing exits 0. No grant notices listed. Confirm opportunities with GrantsNT.
