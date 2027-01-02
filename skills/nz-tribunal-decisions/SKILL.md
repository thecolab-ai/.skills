---
name: nz-tribunal-decisions
description: "Finds published decisions of New Zealand tribunals and specialist courts in the Ministry of Justice decision finder: Human Rights Review Tribunal (privacy), Employment Court, Environment Court, Disputes Tribunal, real estate agent, lawyer and immigration adviser discipline, ACC, benefit and student allowance appeals, Māori Land Court, land valuation, weathertight homes and more. Use for 'recent privacy decisions', 'latest Employment Court decisions' or 'Disputes Tribunal cases about used cars'. Returns titles, dates, the source's summary and PDF links, not the decision text. Does not search by a person's name, and leaves out the Tenancy Tribunal and Employment Relations Authority. For the Supreme Court, Court of Appeal and High Court use nz-case-law. Not legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Ministry of Justice"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.justice.govt.nz/courts/decisions/"
  thecolab.allowed_domains: "www.justice.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# NZ Tribunal Decisions

One search across 27 tribunals and specialist courts whose decisions the Ministry of Justice publishes.

## Commands

```bash
# the bodies covered, their short names and known gaps
python3 scripts/cli.py bodies --json
# newest decisions of one body
python3 scripts/cli.py latest human-rights --limit 5 --json
python3 scripts/cli.py latest employment-court --year 2026 --json
# by subject, statute or citation, in one body or across all of them
python3 scripts/cli.py search "Privacy Act" --body human-rights --year 2025 --json
python3 scripts/cli.py search "leaky building" --json
```

- `latest BODY [--year YYYY] [--limit N] [--json]`
- `search QUERY [--body BODY] [--year YYYY] [--limit N] [--json]`
- `bodies [--json]`

`--limit` is 1 to 100 (default 25). Without `--json` the output is plain text.

## Reading the results

- Each result has `body_name`, `title`, `citation`, `decision_date`, `summary` and `pdf_url`. The summary is
  the source's own short note, not the outcome. To say what was decided, the PDF must be opened by the user.
- `decision_date` is null when the listing does not state one. `--year` uses the site's release year.
- `meta.complete` is false when more matches exist than were read or shown. At most 100 are read.
  `meta.site_total` is the site's own count, and `meta.notes` says what was left out. Pass these on.
- An across-all search keeps only decisions whose citation shows which body made them. Use `--body` to
  include older decisions without one.
- Coverage is uneven: see `references/source-notes.md`. No result does not mean no decision.

## Limits on purpose

- **No search by name.** Words that only match a party or judge are refused (exit code 7). This also blocks
  company and Māori land block names, because the listing cannot tell them apart from people.
- **Names withheld** for `coroners`, `private-security`, `secondhand-dealers` and `secondhand-licensing`.
  Those decisions are about named people's deaths or criminal records, so only the citation, date and link
  are returned. The file name in a link can still contain a name.
- **PDFs are linked, never downloaded.** robots.txt disallows `/assets/`.
- Do not use results to build a picture of a person. Suppression and non-publication orders still apply.

## Source terms

Creative Commons Attribution 4.0 International: "for any purpose, even commercially", with credit to the
Ministry of Justice. Photography, the Coat of Arms and third-party material are excluded
(<https://www.justice.govt.nz/about-this-site/copyright/>).

The site refuses many networks outside New Zealand. That shows as `blocked` (exit code 4), never as an empty result.

## Resources

- `scripts/cli.py` — commands and parser
- `scripts/provenance.py` — result and error envelopes
- `scripts/test_contract.py` — offline tests; `scripts/smoke_test.py` — fixture check and one live probe
- `references/source-notes.md` — endpoint, paging, coverage by body
