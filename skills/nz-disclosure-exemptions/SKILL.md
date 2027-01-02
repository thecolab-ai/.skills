---
name: nz-disclosure-exemptions
description: "Finds and reads the Commerce Commission's exemptions from information disclosure rules: which lines company (EDB), airport or fibre provider (Chorus, Enable, Northpower, Tuatahi) was excused or given more time, what requirement changed, on what conditions and by what new date. Use for 'has Powerco got an exemption', 'why is this asset management plan late' or 'when must Wellington Airport report'. Not for gas, Transpower, price-quality exemptions, whether a company complied, or the disclosed data."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Commerce Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/electricity-lines/information-disclosure-requirements-for-electricity-distributors/exemptions-to-information-disclosure-requirements/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand disclosure exemptions

Reads three Commerce Commission pages (electricity distribution, airports, fibre) and
the decision letters they link to.

```bash
python3 scripts/cli.py list --company "Wellington Electricity"
python3 scripts/cli.py list --sector airports --year 2026
python3 scripts/cli.py list --about "asset management plan" --json
# Read one letter: its url from the list, or enough words of its title to pick one
python3 scripts/cli.py decision "Wellington Electricity 2027"
python3 scripts/cli.py decision "Tuatahi DY26" --find "granted condition"
```

`--sector` is `electricity`, `airports`, `fibre` or `all` (default). Every command takes `--json`.

## Reading the answer

- Do not say what was decided from a title alone. Titles cover grants, refusals,
  amendments and replies. Run `decision` and quote the numbered paragraph.
- `applies_to: "several companies"` marks documents for a whole group. They are included
  in a `--company` search because they may cover that company. Read the letter to see who.
- `company_named: false` means no title read has that name. Check for missing sector pages. It is not proof that there is no exemption.
- `date_in_title` is the date of the Commission's document, not the disclosure year or the deadline.
- `dates` lists every full date in a paragraph, unlabelled. The wording says which is a deadline.
- Look for later documents for the same company. An exemption can be amended or replaced.
- `text_available: false` means a scanned letter (common before 2020) or a pack of other
  organisations' presentations. Give the person the link.
- If `meta.partial` is true, say what `skipped_reasons` lists. Wording struck out in a
  marked-up amendment is left out and counted there.
- `--find` hides the other paragraphs, which may hold conditions.

Names in address blocks, signatures, emails, recognisable personal phone numbers and contact paragraphs are left
out on purpose. Do not go looking for them.

Exit codes: 2 no such document or several match (they are listed), 4 blocked, 5 network
failure, 6 changed page.

Reuse: Commerce Commission material is [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/)
unless marked as a third party's. Attribute the Commission.

Page structure and checks: `references/source-notes.md`.
