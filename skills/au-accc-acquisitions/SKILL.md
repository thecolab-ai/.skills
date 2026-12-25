---
name: au-accc-acquisitions
description: "Search Australia's ACCC Acquisitions Register for merger notifications and waiver applications by title or case number. Get published assessment status, stage, dates and case links. Excludes historical informal reviews and does not infer approval."
license: MIT
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "Australian Competition and Consumer Commission"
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
  thecolab.source_url: "https://www.accc.gov.au/public-registers/acquisitions-and-mergers-registers/acquisitions-register"
  thecolab.allowed_domains: "www.accc.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACCC Acquisitions Register

Use Python 3.10+ with network access and `scripts/cli.py` to read one page of the public
[Acquisitions Register](https://www.accc.gov.au/public-registers/acquisitions-and-mergers-registers/acquisitions-register).
Choose an exact notification or waiver number, an ACCC title search,
or omit both to browse in register order. Title searches can match
word stems and separate words. Quote titles as returned by the register.

```bash
python3 skills/au-accc-acquisitions/scripts/cli.py --case MN-35064
python3 skills/au-accc-acquisitions/scripts/cli.py --title Woolworths --json
python3 skills/au-accc-acquisitions/scripts/cli.py --page 2 --json
```

- Cite the individual case link and number. Keep effective notification
  dates, waiver application dates and determination publication dates
  distinct. Dates are as printed, without a time zone. `meta.latest_data`
  is the latest listed event date on this page. Retrieval is UTC.
- Report the published assessment status and stage only. Assessment
  completion or publication alone cannot establish approval. Open the case
  for the decision. Missing dates and stages are unknown. Entries may lag
  events, particularly waivers published after a decision. The register
  provides no overall freshness timestamp.
- `--json` returns `results` and `meta`. Give the matching total and indicate
  partial pages. Include skipped positions on either page checked.
  Counts include unreadable cards. Pass `next_page` as `--page` until null. Pages start at 1.
  The list can move between requests. A search the ACCC answers with nothing succeeds with no results. It exits 6 while the page also shows a notice that the online registers are closed.
  An out-of-range page exits 2. A changed or unreadable page exits 6.
  See [source notes](references/source-notes.md) for counting and validation.

## Reuse

Source: Based on ACCC data © Commonwealth of Australia. The CLI selects
fields and reformats dates. [ACCC terms](https://www.accc.gov.au/about-us/using-our-website/disclaimer-and-copyright)
apply CC BY 4.0 except the Coat of Arms, logos, third-party material and
express exceptions. Credit the ACCC, mark modifications and avoid implying
endorsement. ACCC asks users to confirm currency and accuracy before publication.
