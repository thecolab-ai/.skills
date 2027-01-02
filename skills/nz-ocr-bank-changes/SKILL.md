---
name: nz-ocr-bank-changes
description: "Read New Zealand FMA OCR pass-through tables for eight banks' floating mortgages and on-call savings. Look up before and after rates and effective dates for new and existing customers in the latest published comparison. No current quotes, fixed rates or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Financial Markets Authority"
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
  thecolab.source_url: "https://www.fma.govt.nz/library/reports-and-papers/ocr"
  thecolab.allowed_domains: "www.fma.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---
# NZ bank changes after an OCR review

Read the latest [FMA OCR comparison](https://www.fma.govt.nz/library/reports-and-papers/ocr).
One read-only request. The site can refuse cloud servers. Use a home
connection if blocked.

```bash
python3 skills/nz-ocr-bank-changes/scripts/cli.py --bank SBS
python3 skills/nz-ocr-bank-changes/scripts/cli.py --kind savings --bank BNZ --json
python3 skills/nz-ocr-bank-changes/scripts/cli.py --kind mortgage --json
```

Omit filters for both tables. Use `--bank` with ANZ, ASB, BNZ, Kiwibank,
SBS, Co-operative, TSB or Westpac. Published entity names such as
"Bank of New Zealand" also work. Both SBS names select the same bank.
Matching ignores case, accents, quotes and dash style.

- Give the publication date (`latest_data`), OCR announcement date and
  standard customer profile with the quoted rates. `ocr_change` is the
  published OCR movement when shown, separate from each product’s
  `change`. Leave a missing movement unknown. The FMA publishes
  voluntary submissions as of its cutoff. Current rates are unknown.
- Preserve the change and elapsed days as printed, including separate
  effective dates for new and existing customers. NZ dates use
  Pacific/Auckland. Retrieval time is UTC.
- Null or a dash means no value supplied. “No product available” applies
  to the specified profile. “Information not submitted” means no submission
  by cutoff. Neither means zero interest. Totals cover the latest tables
  before filtering, including any skipped rows. For partial results, give
  `skipped_count` and the affected entities and table names from `skipped`.
  The historical archive is excluded. No paging.

Tables adapted from the Financial Markets Authority under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[FMA copyright](https://www.fma.govt.nz/copyright/) excludes logos, marks,
design, imagery and third-party material. FMA robots.txt excludes named crawlers including GPTBot and signals search and reference use, with no AI training. Check that your use is allowed.
See [source notes](references/source-notes.md).
