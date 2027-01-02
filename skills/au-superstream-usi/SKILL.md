---
name: au-superstream-usi
description: "Look up Australian SuperStream USIs and published contribution restrictions by APRA fund ABN, product or fund name, or exact Unique Superannuation Identifier. Returns product names and date ranges. No payment instructions, SMSF details or personal eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Business Register, Australian Taxation Office"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://superfundlookup.gov.au/Tools/DownloadUsiList"
  thecolab.allowed_domains: "superfundlookup.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian SuperStream product identifiers

Read the [daily USI and product file](https://superfundlookup.gov.au/Tools/DownloadUsiList)
for APRA funds. Use a fund ABN, exact USI or part of a fund or product name.
Name fragments ignore case, accents, quote and dash styles. Whole words
also match across spacing differences such as Australian Super and
AustralianSuper. Keep each result with its own ABN. The warning flags
searches spanning multiple ABNs, including across pages.
ABNs accept spaces including non-breaking spaces. Different products under one ABN
can have different restriction flags and USIs.

```bash
python3 skills/au-superstream-usi/scripts/cli.py --name AustralianSuper
python3 skills/au-superstream-usi/scripts/cli.py --usi STA0100AU --json
python3 skills/au-superstream-usi/scripts/cli.py --abn "53 226 460 365" --limit 2 --offset 2 --json
```

- Report `skipped_count` and `skipped_records` when present. The footer
  count includes skipped rows. Matching and paging use verified rows only.
  An unconfirmed match with skipped rows exits 6.
- Cite the fund, ABN, product, USI, restriction and both dates together.
  The source says Y asks employers to contact the fund before contributing
  because restrictions may apply. N indicates no restrictions in this file.
  Keep far-future dates such as 9999-12-31 literal.
- The extract may lag the ATO Fund Validation Service. It gives no payment
  instructions, member eligibility or current acceptance guarantee. A
  MySuper product identifier is a separate field in the APRA register.
- Give the report run time (zone unstated) and UTC retrieval time.
  `latest_data` is the run date. Follow `next_offset` until null for all
  matches in file order. Limit defaults to 10 and accepts 1–50. The file
  can change between requests. A miss leaves a USI unknown.

The [Australian Business Register within the ATO](https://superfundlookup.gov.au/Home/About)
owns the data. The [disclaimer](https://superfundlookup.gov.au/Home/Disclaimer)
gives no guarantee of accuracy, currency or completeness. No open licence
or general commercial reuse permission was identified. Check permission
before redistributing. For specified agents including GPTBot and ChatGPT-User,
robots.txt disallows automated access to this path. Check that your use is
allowed. See [source notes](references/source-notes.md).

A complete extract with a matching zero footer returns an empty first page with a warning. A blank or incomplete download exits 6. Unmatched filters in a populated report and offsets past the end still exit 2.
