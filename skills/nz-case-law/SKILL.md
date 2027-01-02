---
name: nz-case-law
description: "Searches official New Zealand court judgments on courtsofnz.govt.nz (Supreme Court, Court of Appeal, High Court) by subject, party, judge or citation, and lists recent judgments by court. Use for 'find judicial review cases', 'latest Supreme Court decisions' or 'what happened in SC 63/2010'. Returns case names, dates, summaries and links to the judgments. Reads the first page of site results, so coverage is partial; use nz-tribunal-decisions for tribunals and the Employment Court. Not legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Courts of New Zealand"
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
  thecolab.source_url: "https://www.courtsofnz.govt.nz/judgments"
  thecolab.allowed_domains: "www.courtsofnz.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# NZ Case Law

Use the read-only Python CLI to retrieve and filter records exposed by the official first-party source.
Every command supports `--json`, bounded requests, stable exit codes, source URLs and retrieval timestamps.

## Commands

```bash
# search published judgments
python3 scripts/cli.py search QUERY --json
# find a neutral citation
python3 scripts/cli.py citation CITATION --json
# filter by court code
python3 scripts/cli.py court CODE --json
# filter by judge
python3 scripts/cli.py judge NAME --json
# discover recent judgments
python3 scripts/cli.py recent --court VALUE --json
# find a judgment identifier
python3 scripts/cli.py judgment ID --json
```

Court codes for `court` and `recent` are `NZSC`, `NZCA` and `NZHC`. `OTHER` currently fails with
`source_schema_failure`: that page is now only an index of links. Use `nz-tribunal-decisions` instead.

Add `--limit N` (1–100) to bound any command. Human output is the default.

## Reading the results

- `record_type: "case_information"` is a page describing a case. It has a file number such as
  `SC 63/2010`, no citation of its own, the `result` where published, and `decisions` linking to the
  judgments. A decision's `citation` is read from the judgment's official file name.
- `coverage` gives `site_total`, how many results were read and `complete`. The site often reports
  thousands of matches; only its first page of 10 is read. Put a phrase in double quotes to narrow it:
  `search '"judicial review"'`.
- An empty list with a `site_total` above zero means nothing on that page was a case showing your words.
  It does not mean there is no case. Read `warnings`.
- `recent` and `court` follow the court's own listing pages up to `--limit` distinct judgments.
  Repeated citations or document URLs are counted once and leave `coverage.complete` false.
  The Court of Appeal and High Court pages hold only recent judgments of public interest.

## Source terms

- Copyright: "You can copy protected information for your personal or in-house use. If you want to copy the
  information for any other use (eg commercial), you need to ask us."
  (<https://www.courtsofnz.govt.nz/utilities/copyright>)
- robots.txt disallows `/search/`. `search`, `citation`, `judge` and `judgment` make one request there per
  command and do not page through it. `recent` and `court` do not use it.

## Coverage and interpretation

- Retrieval only: not legal advice or outcome prediction.
- Coverage is not exhaustive and varies by court and publication date.
- Respect suppression orders, statutory restrictions and source redactions.
- The connector does not bypass portal or bulk-access controls.

The CLI parses official Courts judgment cards and preserves neutral citation, court, date, judge
where published, summary and PDF provenance. Coverage limits are explicit on each record.

## Resources

- `scripts/cli.py` — canonical command entrypoint
- `scripts/test_contract.py` — deterministic repository contract audit
- `scripts/smoke_test.py` — parser fixture and bounded live probe
- `tests/fixtures/judgments.html` — deterministic official judgment-card fixture
- `references/source-profile.json` — command schema, source allowlist and warnings
- `references/source-notes.md` — feasibility, provenance and source limits
