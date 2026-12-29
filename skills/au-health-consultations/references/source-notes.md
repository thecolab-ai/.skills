# Source notes

- Primary owner: Department of Health, Disability and Ageing and Therapeutic Goods Administration
- Primary source: https://consultations.health.gov.au/consultation_finder/?st=open
- Data licence: Commonwealth copyright, non-commercial use only
- Declared outbound hosts: consultations.health.gov.au, consultations.tga.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Each Citizen Space hub serves a public JSON list at
`/api/2.4/json_search_results?st=open&fields=extended`. The open finder
has paged HTML. Its title counts the entire list. For a populated finder check the selected open option, a visible open card and the matching results count. Compare that count to
the feed, including records beyond the first HTML page. Count and identify missing, duplicate, private or out-of-period entries by hub and position. Distinct URLs can share a
title. Allow five seconds between the finder and feed requests.

The optional description search matches the extended feed's `overview` text
locally, excluding markup and link destinations. It returns the match field
without copying the overview. The listed `department` can identify the
responsible branch. An unreadable description leaves a possible match
unverified unless the title already matches.

The feeds provide start and end dates, with no release timestamp.
Use Australia/Sydney for the local calendar check only. At a day boundary
out-of-period entries are skipped.
The trimmed fixture keeps the real field structure, date pairs and type
labels. Titles and paths are synthetic and descriptions are omitted.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

Both agencies request a five-second crawl delay in robots.txt.

On 26 December 2026 both open finders returned “No results found” in the
title and body with an empty consultations list for `keyword=zzqxv9002`.
Both open feeds returned `[]` with the equivalent [public API text
filter](https://help.delib.net/article/350-api-v2-x-developers-guide)
`tx=zzqxv9002`. These probes supplied the empty fixtures. The CLI continues
to compare unfiltered open totals before applying local filters.
The older numeric zero title also requires a complete finder response
and an empty open feed. Conflicting results or service errors fail.
