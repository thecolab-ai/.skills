---
name: auckland-notices-to-mariners
description: "Look up Auckland, New Zealand local notices to mariners by place, event or notice number, including AT notice text and the weekly warnings PDF link. Excludes national notices, live conditions and navigation advice."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "transport"
  thecolab.source_owner: "Auckland Transport"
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
  thecolab.source_url: "https://at.govt.nz/maritime-safety/local-notices-to-mariners"
  thecolab.allowed_domains: "at.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland local notices to mariners

For personal, non-commercial use. Check [source notes](references/source-notes.md)
before use. Run with Python 3.10+ from the skill folder.

```bash
python3 scripts/cli.py search Whau
python3 scripts/cli.py search 52-26 --json
```

Omit the term to list all notices on [AT's page](https://at.govt.nz/maritime-safety/local-notices-to-mariners).
A serial and year separated by a dash such as `7–26` match `07-26` exactly.
Numbers separated by spaces are searched as text. Other queries search
headings, subtitles, panel text and AT's image descriptions and captions
ignoring case, macrons, quote styles and dash variants. Check `images` for
a match found only in an image description. Attribute it accordingly.
No match on a populated page is an error. Read `total` as matches and
`total_listed` as all notices, including skipped sections.

Report these as notices AT lists under “currently in force”. Event dates
can have passed. Do not infer the present state of a hazard or closure,
or use these results for navigation. Preserve dates, times and qualifications
as written. Local dates are Pacific/Auckland. `meta.latest_data` is AT's
page modification date. Retrieval is UTC. The weekly navigation warning
summary has its own date and PDF link. The search excludes PDF contents,
image contents, linked documents and national notices.

If `meta.paging_complete` is false, report `skipped_count` and the names in
`skipped`. Listed counts include skipped records. An incomplete listing
with no verified matches exits 6.

A verified empty listing exits 0. No local notices listed. Navigation hazards unknown.

[AT website terms](https://at.govt.nz/about-us/about-this-site/terms-conditions/website-mobile-app-digital-terms-of-use)
limit access to personal and domestic purposes and authorised business
with AT. Under the [copyright statement](https://at.govt.nz/about-us/about-this-site/terms-conditions/copyright-statement),
credit Auckland Transport and acknowledge copyright, reproduce accurately
and avoid derogatory or misleading use. Personal downloads are limited to
one copy for non-commercial use. Marks require permission.

`scripts/provenance.py` builds envelopes. Use `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for fixture and live checks.
