---
name: auckland-transport-award-references
description: "Why does GETS say No Winner when Auckland Transport lists an award? Match New Zealand contract register references to local MBIE award notices and checked GETS outcomes. Keep TPS, PWP, lots and reused numbers distinct. Cannot verify payments."
license: MIT
compatibility: "Requires Python 3.10+ and local UTF-8 CSV files. Runs offline."
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "government"
  thecolab.source_owner: "Auckland Transport and MBIE"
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
  thecolab.source_url: "https://www.mbie.govt.nz/cross-government-functions/new-zealand-government-procurement-and-property/open-data"
  thecolab.allowed_domains: "www.mbie.govt.nz,at.govt.nz,www.gets.govt.nz"
  thecolab.last_verified: "2026-12-15"
  thecolab.health: "gated"
  thecolab.maintainer: "@tom19880509-star"
---

# Auckland Transport award references

Use this offline check when reconciling an Auckland Transport (AT) award register
with Ministry of Business, Innovation and Employment (MBIE) award notices.
For live GETS notice lookup, use `gets-procurement-nz` separately.

1. Follow [the source notes](references/source-notes.md) to prepare a public
   register transcription and one or two award exports. Keep full identifiers as
   text. Optionally code outcomes after checking the corresponding GETS pages.
2. Run the following from the repository root with the synthetic fixtures first.
   Substitute local file paths to check actual data. Omit `--notices` if the
   outcomes have yet to be read.

```sh
d=skills/auckland-transport-award-references/tests/fixtures
python3 skills/auckland-transport-award-references/scripts/cli.py --register "$d/register.csv" --awards "$d/awards.csv" --notices "$d/notices.csv" --json
```

The example has three register entries. Two references match in full. One shares only its numeric stem. See the [worked example](references/source-notes.md).

3. Optionally add `--previous old-awards.csv` for a strictly earlier release.
   Use `--start YYYY-MM-DD` and `--end YYYY-MM-DD` for inclusive register
   creation dates. Inspect the excluded and ambiguous counts before comparing
   outcomes.
4. For each review flag, reopen the register page and the matching notice.
   Check lot, scope, dates and retenders. Report conflicting labels as questions.
   The comparison cannot establish payment, delivery, financial loss or misconduct.

Run `scripts/test_contract.py` and `scripts/smoke_test.py` inside this skill
with Python for offline validation.
