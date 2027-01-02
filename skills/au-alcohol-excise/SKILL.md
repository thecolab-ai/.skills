---
name: au-alcohol-excise
description: "Australian ATO alcohol excise duty rates by delivery date and tariff item for beer, spirits and other excisable beverages. Read AUD per litre of alcohol, Free entries and the published container and strength descriptions. No wine tax, tariff classification, eligibility or duty calculation."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Taxation Office"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.ato.gov.au/businesses-and-organisations/gst-excise-and-indirect-taxes/excise-on-alcohol/excise-duty-rates-for-alcohol"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian alcohol excise rates

Read the two published periods on the [ATO alcohol excise page](https://www.ato.gov.au/businesses-and-organisations/gst-excise-and-indirect-taxes/excise-on-alcohol/excise-duty-rates-for-alcohol).
Use Python 3.10+ and Australia/Sydney time zone data from the library root.

```bash
python3 skills/au-alcohol-excise/scripts/cli.py 2026-08-03 --tariff 1.11
python3 skills/au-alcohol-excise/scripts/cli.py 2026-08-02 --tariff 2 --json
python3 skills/au-alcohol-excise/scripts/cli.py 2026-12-08 --tariff 3.5
```

- Supply the Australian delivery date through today in Sydney. Coverage
  moves with the two rate columns. The examples use the schedule updated
  8 December 2026. Preserve the effective period, page update date
  (`latest_data`), UTC retrieval time, source URL and open-ended warning.
- Use the exact tariff string. For example, `1.10` differs from `1.1`.
  Omit `--tariff` for all 19 rows. One page contains three rate tables.
  Some beer codes have two container descriptions. Retain both. A slash
  separates list entries in a container description.
- Use `rate` and `meta.period` for the supplied date. For comparisons,
  pair `previous_rate` and `current_rate` with `meta.previous_period` and
  `meta.current_period`. Current means the later published column. Each
  row includes its table category. Typographic date dashes are accepted.
- Rates are AUD per litre of alcohol. Preserve the beer note about alcohol
  content above 1.15% by volume. Keep “Free” and the full description
  together. Do not select a classification, infer an approval, calculate
  duty or extend results to wine equalisation tax. The ATO publishes
  simplified tables. Check [source notes](references/source-notes.md).

Report `meta.skipped_count` and `meta.skipped` whenever rows were skipped.

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Results filter by date and tariff
and normalise whitespace.
