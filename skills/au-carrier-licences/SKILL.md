---
name: au-carrier-licences
description: "Search Australian telecommunications carrier licences by company, former name, registration text or licence number. Shows ACMA status, grant and end dates, notes and condition links. Excludes radio spectrum, nominated carrier declarations and retail coverage."
license: MIT
compatibility: "Requires Python 3.10+, IANA time zone data for Australia/Sydney and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Australian Communications and Media Authority"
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
  thecolab.source_url: "https://www.acma.gov.au/register-licensed-carriers"
  thecolab.allowed_domains: "www.acma.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian telecom carrier licences

Search the [ACMA register of licensed carriers](https://www.acma.gov.au/register-licensed-carriers)
and verify totals against the [ACMA summary](https://www.acma.gov.au/register-carrier-licences-and-nominated-carrier-declarations).
Use a name, registration text or notes fragment. Matching ignores case,
accents, quotes and dash styles. Check `matched_field` before describing
a note as a name. Numbers match
a whole licence number or a full numeric registration
identifier, including a former ABN. Spaces are optional. Keep leading zeros.
Labels such as `Licence #287`, `ACN 054 365 696` and `ABN 66041686215` work.
An incomplete label and number such as `ABN 37` can match literal registration
text as printed. Treat these as search results, never as verified ID matches.

```bash
python3 skills/au-carrier-licences/scripts/cli.py "NBN Co"
python3 skills/au-carrier-licences/scripts/cli.py 467 --json
python3 skills/au-carrier-licences/scripts/cli.py "146 294 199" --json
```

- Report each legal name, licence number, registration field,
  `licence_status`, dates as printed and any notes or warnings.
  Keep former names and the context for “See note”. Blank dates are
  unknown. The registration column can contain a place instead of an ID.
- Report any `skipped_count` and `skipped` details. The register total includes
  skipped entries. A miss in a partial register exits 6.
- Include both source URLs, dates and UTC retrieval times. ACMA's
  count date in `meta.summary_source` can differ from the register
  page update in `meta.latest_data`. Date checks use Sydney local
  dates (AEST/AEDT). Flag either source older than 90 days.
- Links point to licence documents and conditions without verifying
  their contents. No licence advice, radio spectrum, nominated carrier
  declarations, coverage or checks on a retailer's trading status.

Australian Communications and Media Authority © Commonwealth of Australia.
The [copyright notice](https://www.acma.gov.au/copyright-notice) applies
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions
for the Coat of Arms, logos, emblems, images, third-party and trade mark
material. Credit ACMA, link the licence and state changes. The register
is filtered and reformatted and the sample is trimmed.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for fixture and live checks.
`scripts/provenance.py` formats results.

A zero total for all licences ever granted is inconsistent with the published history and exits 6.
