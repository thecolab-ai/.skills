---
name: nzqa-qualifications
description: "Look up New Zealand qualifications and unit or achievement standards on NZQA's register: which qualifications exist in a field, their level, credits, purpose and status, which organisations offer them, and whether a standard is current, expiring or expired and what replaced it. Use for questions such as what Level 4 plumbing qualifications are there and who offers them, or is unit standard 20257 still current. Does not cover fees, course dates, entry decisions, NCEA results, or recognition of overseas qualifications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "New Zealand Qualifications Authority"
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
  thecolab.source_url: "https://www.nzqa.govt.nz/nzqf/search/index.do"
  thecolab.allowed_domains: "www.nzqa.govt.nz,www2.nzqa.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZQA qualifications and standards

## CLI

```bash
python3 skills/nzqa-qualifications/scripts/cli.py search plumbing --level 4 --json
python3 skills/nzqa-qualifications/scripts/cli.py get 2660 --json
python3 skills/nzqa-qualifications/scripts/cli.py providers 2660 --json
python3 skills/nzqa-qualifications/scripts/cli.py standards 20257 --json
python3 skills/nzqa-qualifications/scripts/cli.py standards beekeeping --current --json
```

- `search TEXT [--level 1-10] [--type certificate|diploma|degree|postgraduate] [--status current|expiring|discontinued|all] [--limit N]` - qualifications by title words or number. Current ones only by default.
- `get NUMBER` - purpose, graduate profile, pathways, level, credits, status and review date. Numbers can have letters, such as `CN0617`.
- `providers NUMBER` - organisations approved to offer it.
- `standards TEXT|NUMBER [--level 1-10] [--current] [--limit N]` - unit, achievement and skill standards, with status and what replaced them.

All commands take `--json`.

## Reading the results

- **`search` stops at 200.** NZQA lists only the first 200 matches ("business" has 399). `meta.truncated` and `warnings` say when that happens. Narrow the search; do not call the list complete.
- **Approved is not the same as running.** A listed provider may not have a course now, and lists stay up for discontinued qualifications. Send people to the provider for dates, fees and entry.
- `provider_count: null` in search means the results page names no provider. That is not zero: run `get`, which gives 0 only when NZQA says nobody offers it.
- Standards: `status` is `current`, `expiring` (with the last assessment date in `notes`) or `expired`. `replaced_by` lists the successors NZQA names. An empty list means it names none. `replacement_note` has NZQA's words, which may instead say what this standard itself replaced.
- An unknown number is an error, not an empty answer.
- NCEA pass rates and results by standard: use `nzqa-ncea-stats`.

## Terms

[CC BY 4.0](https://www2.nzqa.govt.nz/about-this-site/copyright/). Attribute NZQA. robots.txt allows these pages.

## Resources

- CLI: `scripts/cli.py`; output helper: `scripts/provenance.py`
- Page addresses and traps: `references/source-notes.md`
