---
name: au-austender-contracts
description: "Australian Government contracts on AusTender by CN number. Look up the supplier, agency, reported AUD contract values, dates and amendment releases. Excludes open tenders and actual spending."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Government Department of Finance"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://api.tenders.gov.au/ocds/findById/CN4297520"
  thecolab.allowed_domains: "api.tenders.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AusTender contract notices

Look up one Australian Government contract using the base CN number. The [AusTender OCDS API](https://github.com/austender/austender-ocds-api) documents coverage from 1 January 2013.

```bash
python3 skills/au-austender-contracts/scripts/cli.py CN4136480
python3 skills/au-austender-contracts/scripts/cli.py CN4297520 --json
```

Return the agency, supplier, description, period and AUD value for each release. Use the base ID even for questions about an amendment. Sequence 0 is the original notice. The last row is the highest numbered amendment present, or the original when it stands alone. **Do not add the values.** Each decimal string gives the contract value for that version. Payments, delivery and current contract performance are outside this source. An absent supplier ABN is unknown.

Contract calendar dates use ACT local time (`Australia/Sydney`) with daylight saving. Release and retrieval timestamps are UTC. Several amendments can share a release timestamp. Quote the version, release date and source URL with each value. The total counts releases for this CN in a single package.

An invalid or rejected CN exits 2. A block or service failure exits 4 or 5. Unsupported structures, including multiple suppliers, gaps or unverified final releases, exit 6. See [source notes](references/source-notes.md).

Credit AusTender, Australian Government Department of Finance. [Terms of use, section 5](https://www.tenders.gov.au/infolinks/termsofuse) specify CC BY 3.0 Australia with exceptions for the Commonwealth Coat of Arms, Approach to Market materials and otherwise marked content. Third-party rights may require permission. Approach to Market materials have separate restrictions on reuse and commercialisation and are excluded here.
