---
name: qld-card-discounts
description: "Look up Seniors Card and Carer Business Discount Card offers and Companion Card venues in Queensland, Australia. Filter by business, category, suburb or postcode. Returns published conditions, not eligibility or confirmation of acceptance."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Queensland Government"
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
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/business-discount-directory"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland card discounts

Search the [Queensland Government Business Discount Directory](https://www.data.qld.gov.au/dataset/business-discount-directory)
using Python 3.10+ and internet access, from this folder. No key required.

```bash
python3 scripts/cli.py seniors --name "Australia Zoo" --suburb Beerwah
python3 scripts/cli.py carer --category dentists --postcode 4870 --json
python3 scripts/cli.py companion --name "Event Cinemas" --postcode 4000 --json
```

- `seniors` uses the Senior Scheme flag covering Seniors Card, Seniors Card +go
  and Seniors Business Discount Card listings. `carer` uses the Carer Scheme
  flag. Return the full offer and flags together, including exclusions, dates
  and card wording that may narrow or contradict a flag. Keep AUD amounts
  and Queensland time (AEST, UTC+10).
- `companion` searches a separate list of participating venues. It supplies
  no prices or discount terms. Never transfer an offer between schemes.
- Filters combine. Suburb and four-digit postcode match exactly. Name
  searches trading, outlet or venue names by fragment. Category searches
  both category levels where available. Text matching ignores case and
  normalizes whitespace. Omit filters for all scheme rows.
- Null fields are unpublished. Address filters can miss mobile, online and
  unlocated businesses. Category can be blank, particularly for venues.
  Report directory entries as published, including duplicates. A listing
  does not establish eligibility, service area or current acceptance.
  Expired offers can remain listed. Include all warnings.
- Cite publisher, dataset, CSV modification date and UTC retrieval time.
  Give returned and total CSV row counts. If partial, report skipped rows
  and avoid claiming exhaustive coverage.

Queensland Government publishes these files under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the source and licence and identify changes. This lookup selects fields,
filters rows and adds warnings. [robots.txt](https://www.data.qld.gov.au/robots.txt)
disallows automated access to the catalogue API path. Check that your use is
allowed. See [source notes](references/source-notes.md).

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
