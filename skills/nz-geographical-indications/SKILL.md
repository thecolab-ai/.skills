---
name: nz-geographical-indications
description: "Search New Zealand domestic wine and enduring geographical indications on the IPONZ register by name, region or IP number. Check listed registration and wine renewal dates. Excludes overseas entries, legal advice, boundary tests and permission to use a name."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Intellectual Property Office of New Zealand"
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
  thecolab.source_url: "https://www.iponz.govt.nz/get-ip/geographical-indications/register/?location=nz"
  thecolab.allowed_domains: "www.iponz.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# IPONZ domestic geographical indications

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py --search Otago
python3 scripts/cli.py --kind enduring --json
python3 scripts/cli.py --ip 1004 --json
python3 scripts/cli.py --ip 1028
```

Search part of an indication name or region, ignoring case, accents
and variants of quotes and dashes. Alternatively, supply an exact
IP number. Only `--ip` on a wine record retrieves submission, filing,
acceptance and renewal dates. The enduring entries have no equivalent
profile. Filter by `--kind wine` or `--kind enduring`. Omit filters for
the NZ list. No match is an error.

Where IPONZ states a `local_count`, `--ip` also returns the names in
`local_indications`. These areas may be wholly **or partly** within the
named indication. A null count means the card gives no count.

Include the published status and registration date with each result.
Dates are NZ calendar dates. The register gives no overall update date.
Retrieval is UTC. Add `--json` for `listed` domestic entries and `total`
verified matches. Report any `skipped_count` and names in `skipped`
when `partial` is true. A miss on a partial page exits 6. These results
exclude overseas registrations. They cannot determine a boundary, entitlement to use a name or legal position.

Credit the [Intellectual Property Office of New Zealand](https://www.iponz.govt.nz/get-ip/geographical-indications/register/?location=nz)
and acknowledge Crown copyright. [IPONZ terms](https://www.iponz.govt.nz/about-iponz/terms-of-use/)
require accurate, non-misleading use and attribution and prohibit
commercial sale or distribution of Crown material. The [copyright notice](https://www.iponz.govt.nz/about-iponz/copyright/)
excludes IP registers from the website reproduction permission. Do
not assume permission to republish register content. Third-party rights
apply separately. MIT covers the code. See [source notes](references/source-notes.md).
