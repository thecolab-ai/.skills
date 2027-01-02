---
name: nsw-local-court-fees
description: "Look up NSW Local Court fees in Australia for small claims, civil filings, criminal matters, subpoenas, transcripts and Sheriff services. Returns published wording and fee conditions. Excludes industrial court fees, legal advice and calculations."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Local Court of New South Wales"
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
  thecolab.source_url: "https://localcourt.nsw.gov.au/locations--lists-and-forms/forms-and-fees/fees.html"
  thecolab.allowed_domains: "localcourt.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Local Court fees

Run from the skill folder. Each command reads the public fee schedule once.

```bash
python3 scripts/cli.py --search "small claims"
python3 scripts/cli.py --section criminal --search transcript --json
```

Omit both filters to list all covered items. Combine an optional section
(`civil`, `miscellaneous`, `criminal` or `sheriff`) with a case-insensitive
substring anywhere in the item. Search all sections when unsure. For example,
the Court lists subpoenas under miscellaneous. The Chief Industrial Judge's
Court has separate fees outside this lookup.

- Quote the heading and complete wording in Australian dollars. Preserve
  standard and corporation labels, exceptions, per-page rates, levies and
  any row warning. The guard property entry has conflicting figures at
  verification. Leave the amount unknown. Never turn N/A into zero.
- Report `effective_from` and the page update date (`latest_data`), both
  Sydney calendar dates. Retrieval is UTC. Report `returned` of `total`
  covered list items. `list_position` is the item's order within a section.
- Do not infer the applicable category, calculate a bill or give legal advice.

Credit the State of NSW, Local Court of New South Wales, Fees. Indicate
selection and whitespace changes. The linked [DCJ copyright and disclaimer](https://dcj.nsw.gov.au/statements/copyright-and-disclaimer.html)
states CC BY 4.0 unless otherwise specified, with exclusions including State
symbols, third-party and personal material and separately hosted content.
No endorsement. For web links use the [Court homepage](https://localcourt.nsw.gov.au/)
or another high-level page in a new window without framing or official marks.

See [source notes](references/source-notes.md) for parsing and failures.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
JSON uses `scripts/provenance.py`.

The court’s robots.txt excludes /search.html and HTML URLs with query strings, so use the plain fees URL.
