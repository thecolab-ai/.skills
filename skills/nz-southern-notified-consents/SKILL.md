---
name: nz-southern-notified-consents
description: "List publicly notified resource consent applications with Otago Regional Council and the stage each has reached: open for submissions, submissions closed, awaiting hearing, being heard, decision pending or released, or archived. Also gives the purpose, location, submission deadline and documents for one case, such as a landfill, mine or wastewater discharge. Otago Regional Council only. Not Southland, whose website refuses automated requests, and not city or district council building and land use consents."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Otago Regional Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.orc.govt.nz/consents-and-compliance/current-notified-applications"
  thecolab.allowed_domains: "www.orc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Otago notified resource consents

Cases on [Otago Regional Council's notified applications page](https://www.orc.govt.nz/consents-and-compliance/current-notified-applications).

This skill covers Otago only. Environment Southland's website refuses automated requests, so for Southland give the
person [its notified consents page](https://www.es.govt.nz/environment/consents/notified-consents).

## Commands

Run from this directory. Both commands accept `--json`.

```bash
python3 scripts/cli.py cases --json
python3 scripts/cli.py cases --stage open --json
python3 scripts/cli.py cases --stage archived --search "Port Otago"
python3 scripts/cli.py case RM23.185 --json
python3 scripts/cli.py case RM23.185 --section decision --json
```

- `cases` lists applications by stage. Archived ones are left out unless you ask for them.
- Stages: `open`, `submissions-closed`, `awaiting-hearing`, `being-heard`, `decisions`, `archived`.
- `case` gives the purpose, location, submission deadline wording and documents for one application.

## Answering

- An empty `open` list is a real answer when the notes say the council shows "None currently".
- `decisions` means "Decisions pending or released". Do not say a decision has been made unless a decision
  document shows it.
- Quote `submission_deadline_text` as published. Do not work out whether someone can still submit.
- Give `latest_data`, the date the council last updated the page.
- Files that hold or name submissions are counted, not listed. Do not pass on people's contact details from
  a case page.
- If `purpose` is `null`, the page has no public notice wording. Use `related_pages`.
- District and city councils publish their own notified consents.

## Terms

© Otago Regional Council. The [terms](https://www.orc.govt.nz/privacy-and-tscs) allow personal, informational
and not-for-profit use, with a prominent acknowledgement of the council's copyright.

See [source notes](references/source-notes.md) for the page layout and gaps.
