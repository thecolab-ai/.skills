# Source notes

- Primary owner: Forestry Corporation of NSW
- Primary source: https://forestclosure.fcnsw.net/indexframe
- Data licence: © State of New South Wales through Forestry Corporation. Restrictions apply.
- Declared outbound hosts: forestclosure.fcnsw.net, www.forestrycorporation.com.au (link only)
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public [closures page](https://www.forestrycorporation.com.au/visiting/closures)
embeds the forestclosure index. One GET reads all linked text entries
before the browser filters by map viewport. No paging was visible. The
CLI checks consecutive list positions, unique notice IDs and the number
of map layers. On 23 December 2026 it found 49 notices and 49 layers.
An empty list without a published zero is unverified. Missing or truncated lists, paging controls and duplicate IDs also fail.
A malformed ID, title or date skips only that notice. An unreadable ID is null. The CLI reports the skipped ID, title
and reason, and exits 6 if no verified match remains on a partial index.

JSON uses `meta` and `results`. `total_listed` precedes local filtering.
`paging_complete` covers the list only. A detail lookup makes one more
GET after finding an exact ID in that list. Title and both date fields
must still agree. Detail includes the text from More Information in
reading order, without HTML formatting, images or links. The Documents
section supplies attachment labels only. Files are never requested.

The source renders its UTC timestamps as dates. The CLI uses eastern NSW
calendar dates and keeps the original values in `source_start` and
`source_until`. Neither is a publication date. There is no independent
freshness timestamp. An elapsed end date stays visible even if the
description says the closure is indefinite.

Errors exit 2 for invalid input or no match, 3 for missing zone data,
4 for blocking or throttling, 5 for upstream failure and 6 for unverifiable
data. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py`
for one live index request. Synthetic notices use the observed structure
because the publisher restricts redistribution.

The corporation’s robots.txt allows general access. The notice host returned 403 for robots.txt from New Zealand and 404 from Australia.
