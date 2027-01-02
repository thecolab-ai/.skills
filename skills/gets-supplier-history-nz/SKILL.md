---
name: gets-supplier-history-nz
description: "Why did a supplier name or NZBN change on an old New Zealand tender? Compare two local MBIE GETS supplier CSV snapshots by RFx ID. Check historical supplier data, repeated profiles and revised downloads. Cannot verify payments."
license: MIT
compatibility: "Requires Python 3.10+ and two original local CSV files. No network access."
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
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
  thecolab.allowed_domains: "www.mbie.govt.nz"
  thecolab.last_verified: "2026-12-15"
  thecolab.health: "gated"
  thecolab.maintainer: "@tom19880509-star"
---

# GETS supplier history

Use this when someone has two releases of MBIE's seven-column GETS supplier export and wants to check changes to the published records over time. For an individual award notice, use the companion gets-procurement-nz skill.

## Compare releases

Keep the original bytes. Record both capture times and put the earlier report first. For two captures with the same report date, use capture order. Avoid spreadsheet re-saves.

From the repository root, run the supplied synthetic example.

```sh
python3 skills/gets-supplier-history-nz/scripts/cli.py compare skills/gets-supplier-history-nz/tests/fixtures/before.csv skills/gets-supplier-history-nz/tests/fixtures/after.csv --json
```

Check the example first. Its six matched tender IDs include five comparable NZBN pairs. Two labels change and one NZBN changes. These counts answer different questions. See the [worked example](references/source-notes.md).

Replace the two paths with the original local CSVs for a real comparison. The default shows totals. Add `--detail changes --json` for changed RFx IDs, record numbers and contrasting groups, or `--detail all --json` for all IDs with one row in each release. No network calls are made.

1. Check report dates, encodings, SHA-256, counts and exclusions first. Both files must decode the same way (`utf-8-sig`, or `cp1252` for a clean Windows-1252 pair). The command exits 6 and names the file when one file needs the Windows-1252 fallback and either shows UTF-8 mojibake (Ã, Â, â€) or the other file is UTF-8, because the mixed text would count as false name changes. It also exits 6 for the same path given twice or a file over 100 MB. Check an exact NZBN independently of the displayed name. Scientific notation cannot establish all digits. With zero comparable pairs, report the NZBN comparison as unavailable.
2. Compare both changed and unchanged groups. Check the original notices for lots, joint awards and corrections. Do not count overlapping comparisons twice.
3. For independent replication, give each reviewer the same source files and scope. Keep prior findings separate until the reviewers record their own results and counterexamples. Investigate differences against the original records.
4. Report a change in a published field only. An award notice and a dated register extract can help with identity. Payment and delivery require separate records.

Read [source notes](references/source-notes.md) for the method and limits. Run `scripts/test_contract.py` and `scripts/smoke_test.py` with Python to check the interface and synthetic examples offline.
