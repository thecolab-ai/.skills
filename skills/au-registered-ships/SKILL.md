---
name: au-registered-ships
description: "Look up vessels in Australia’s published AMSA registered ships download by name, official number, IMO number or home port. Includes length, completion year, type and provisional or registered status. No ownership, live tracking or certified extracts."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Australian Maritime Safety Authority"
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
  thecolab.source_url: "https://www.amsa.gov.au/vessels-operators/ship-registration/list-registered-ships"
  thecolab.allowed_domains: "www.amsa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian registered ships

Read the complete workbook linked by [AMSA's list of registered ships](https://www.amsa.gov.au/vessels-operators/ship-registration/list-registered-ships).
Run from this skill folder.

```bash
python3 scripts/cli.py --name "Spirit of Tasmania"
python3 scripts/cli.py --imo 9936587 --json
python3 scripts/cli.py --status provisional --type yacht
```

- Combine `--name` and `--type` substrings with exact `--home-port`,
  `--status` (Registered or Provisional), six-digit `--official` number
  and seven-digit `--imo` (optional IMO prefix). Text matches ignore case.
  These filters apply locally to one workbook. With no filters, browse all rows.
- If `meta.partial`, give `skipped_count` and identify the ships and worksheet
  rows in `skipped`. Counts and pages of matches cover verified rows only.
  `workbook_rows` includes skipped rows and excludes the header.
  All rows sharing an official number are withheld. A miss or unavailable
  page in a partial register exits 6 because skipped rows could match.
- Report `returned` of `total` matches and `page` of `pages`. To continue
  use `--page` with `next_page` until null. Pages contain up to 25 entries in
  workbook order. Only single-page results have `paging_complete` true.
  Repeated calls may see a revised workbook.
- Give the workbook link, filename date (`meta.latest_data`) and UTC
  retrieval time. The index page's edit date (`index_updated`) may differ.
  Quote the printed registration status, including Provisional. Length
  is in metres. A null IMO or completion year is unknown.
- The workbook does not establish ownership, current location, registration
  since its publication, or which register applies. Do not apply the online
  search table's asterisk convention to workbook names. For certified
  information refer to AMSA.

Credit **© Australian Maritime Safety Authority 2020** and note any filtering
and formatting. [AMSA copyright](https://www.amsa.gov.au/copyright) specifies
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise
specified, excluding the Commonwealth Coat of Arms, agency logo and third-party
content.

See [source notes](references/source-notes.md) for parsing and error handling.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live
lookup. JSON uses `scripts/provenance.py`.

AMSA robots.txt excludes /search/ and requests at least 10 seconds between requests, including across runs.

A header-only register exits 0 on page one when the worksheet and table bounds agree and both sets of headers match. Registration remains unknown.
