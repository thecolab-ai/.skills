---
name: nz-sheep-dog-trials
description: "Look up New Zealand sheep dog trial dates for 2027 by regional centre and club. Read NZSDTA centre listings and national cancellation, postponement and date change notices. Coverage varies by centre. No results, entries or confirmation a trial is going ahead."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "New Zealand Sheep Dog Trial Association Inc."
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.nzsheepdogs.co.nz/waikato"
  thecolab.allowed_domains: "www.nzsheepdogs.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ sheep dog trials in 2027

Check one [NZSDTA centre page](https://www.nzsheepdogs.co.nz/waikato)
and read the [national changes](https://www.nzsheepdogs.co.nz/cancellations-postponements-datechanges)
together. The centre pages include old entries. This lookup only returns
buttons explicitly marked 2027. Some are championship labels without a date.

```bash
python3 scripts/cli.py wairarapa-shb --club Martinborough
python3 scripts/cli.py waikato --club Morrinsville --json
python3 scripts/cli.py marlborough-nelson --club Wairau --json
```

Use northland, waikato, king-country, taranaki, wanganui, wairarapa-shb
(Wairarapa and Southern Hawke's Bay), hawkes-bay, poverty-bay,
marlborough-nelson, canterbury, north-otago, otago or southland.
Quoted centre names such as "Hawke’s Bay" and
"Wairarapa & Southern Hawke’s Bay" also work. Centre and club
matching ignores case, macrons, apostrophes and dash style. The club filter
matches part of the full label. It allows common club suffixes to differ
(CC, CDC, CDTC, DTC, SDTC). Keep the source spelling in the answer.
Omit it for all 2027 labels on that page.

- Report the exact listing, centre URL and retrieval time. Preserve unusual
  dates and spelling. Dates are as printed in NZ, with no times given.
- Always check the separate national notices in the metadata for changes,
  even with a club filter. Include relevant changes with their source and
  retrieval time. Report conflicts. A change may use a different club suffix.
  With a club filter, `matching_notices` highlights text matches across all
  centres. Check the region and year in each notice. A notice may give the
  only 2027 date even when `results` is empty. A club miss on a populated
  page exits 2 and still includes the notices.
- Report `skipped_count` and `skipped` for conflicting labels or unreadable
  notices. Regional totals include skipped 2027 labels.
- One page per source. Coverage is partial even when paging is complete.
  The association's undated national table can disagree with the centres.
  Neither page confirms an event is proceeding. Verify with the club.
- At verification Canterbury, North Otago and Otago had no explicit 2027
  listings. Southland had one. Missing dates do not mean no events.

© New Zealand Sheep Dog Trial Association Inc. No open licence or commercial
reuse permission identified. The [app terms](https://www.nzsheepdogs.co.nz/sheepdogapprrivacypolicyandtermsandconditions)
are specific to its app. Credit NZSDTA and check before reuse.
See [source notes](references/source-notes.md).

The association’s robots.txt allows search, AI input and training.
