---
name: nz-massey-accommodation
description: "Check Massey University student accommodation in New Zealand. Look up full-year costs, catering, beds, walking times and contract dates in Palmerston North, Auckland or Wellington. No applications or vacancy information."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,wellington,manawatu-whanganui"
  thecolab.category: "education"
  thecolab.source_owner: "Massey University"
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
  thecolab.source_url: "https://www.massey.ac.nz/student-life/accommodation/"
  thecolab.allowed_domains: "www.massey.ac.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Massey student accommodation

Use Python 3.10+ and public internet access from this folder. Read one
campus per call. No login is needed.

```bash
python3 scripts/cli.py manawatu --json
python3 scripts/cli.py wellington --hall "The Cube"
python3 scripts/cli.py auckland --json
```

Choose `manawatu`, `Manawatū` or `"Palmerston North"` for the same campus.
Omit `--hall` for the whole comparison or pass part of a printed name,
ignoring case, macrons, quotes and dash style. `--hall "Pukeko Hall"` finds
the shared Pūkeko and Tūī column. Keep the full label and treat beds as
the capacity of the whole column. Omit `--json`
for text. Coverage is limited to the comparison table for that campus.
Some residences have a separate profile or share a column.

- Cite [Massey University](https://www.massey.ac.nz/student-life/accommodation/),
  the campus URL, fee year (`latest_data`) and UTC retrieval time.
  Return full-year amounts in dollars (NZD assumed) with catering and
  `cost_note`. Manawatū excludes the deposit. Keep slash-separated
  costs together without assigning them to meal plans. Use `housing_style`,
  `room_size` or `hall_community` for room details when present. Attribute
  `ideal_for` to the comparison table. It gives a suggested age group
  and can differ from the residence description. No eligibility decisions,
  vacancies or application decisions.
- Report `campus_terms` separately. These are published calendar dates
  in Pacific/Auckland. Keep specialist and semester dates labelled.
  Never infer a term-specific or weekly price from the full-year figures.
  Preserve restrictions in `payment_options`, including domestic-only
  weekly payments. A missing note or list is unknown.
- The pages are unpaged. Report `total` comparison columns, `verified`
  and `returned` counts. A blank comparison makes the total unknown.
  Return verified campus terms or payment options as partial results.
  A hall lookup or a page with no verified sections exits 6.
  Exit 2 means invalid input or no match, 4 blocked or rate limited,
  5 unavailable and 6 unverifiable data.

© Massey University. All rights reserved. The [university disclaimer](https://www.massey.ac.nz/about/disclaimer/)
gives no open reuse licence. No commercial reuse permission was found.
MIT covers the code. See [source notes](references/source-notes.md).

Run `python3 scripts/test_contract.py` offline and
`python3 scripts/smoke_test.py` for a live check.

Massey’s robots.txt excludes /search/. This lookup reads the accommodation page directly.
