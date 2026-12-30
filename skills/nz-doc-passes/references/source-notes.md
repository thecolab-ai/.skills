# Source notes

- Primary owner: Department of Conservation (NZ)
- Primary source: https://www.doc.govt.nz/parks-and-recreation/places-to-stay/stay-at-a-campsite/booking-and-paying/campsite-pass/
- Data licence: Crown copyright. CC BY 4.0 with exceptions.
- Declared outbound hosts: www.doc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one annual pass and its exclusion page, with the sitemap for both edit dates.
All three requests are unpaged. No update schedule is given. As a freshness
guard reject future edits and warn for pages last edited more than 365 days ago.

- [Campsite Pass](https://www.doc.govt.nz/parks-and-recreation/places-to-stay/stay-at-a-campsite/booking-and-paying/campsite-pass/) and [exclusions](https://www.doc.govt.nz/parks-and-recreation/places-to-stay/stay-at-a-campsite/booking-and-paying/campsite-pass/campsite-pass-exclusions/).
- [Backcountry Hut Pass](https://www.doc.govt.nz/parks-and-recreation/places-to-stay/stay-in-a-hut/booking-and-paying/backcountry-hut-pass/) and [exclusions](https://www.doc.govt.nz/parks-and-recreation/places-to-stay/stay-in-a-hut/booking-and-paying/backcountry-hut-pass/backcountry-hut-pass-exclusions/).

The campsite age bands are row headings. The hut prices are a list.
Selected paragraphs cover start dates, cancellations, membership proof,
booking confirmation, fees and use. The discounts link comes from the pass page.
Local searches retain all sections. An empty selection with damaged exclusions
or empty regional lists exits 6. Malformed prices, missing campsite start-date
or booking confirmation text and damaged list items appear in `meta.skipped_records`.
Check both ends of a seasonal window for valid dates. Preserve DOC's relative
Labour weekend wording and allow 29 February in yearless rules.
Exclusions keep the source order, including repeated names. DOC provides
no independent count. List items under a track can specify a period
without a year. No year or coverage outside that period is inferred.

Fixtures are trimmed adaptations of those four Department of Conservation
pages under CC BY 4.0. Exit codes are 2 for invalid input, 4 blocked,
5 unavailable and 6 changed, stale or incomplete data.

DOC robots.txt excludes /api/ and /search-results/ from crawling. This lookup avoids both paths.
