# Source notes

- Primary owner: XMLTV.net
- Primary source: https://xmltv.net/
- Data licence: Free guides. No explicit redistribution terms found.
- Declared outbound hosts: xmltv.net, www.xmltv.net
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

One XML file per city. Use HTTPS for the listed XML paths. Read channel
IDs and logical channel numbers, then convert explicit programme offsets
to UTC before checking overlaps and local calendar boundaries. Canberra
uses Australia/Sydney. The final URL must use HTTPS on xmltv.net or
www.xmltv.net, the default port and the exact city XML path without a query.
When the file contains programmes, at least one channel's time range
must span retrieval or lookup time. A gap within that range still
allows known starts to be reported. A zero count in such a file requires
a full local day on at least one channel and no gaps on selected channels
that carry programmes. A station without programmes is reported as a gap.
There is no independent station total or second page.

Optional result fields preserve the guide's `sub-title` as `subtitle`,
the `SxxExx` episode number as `episode`, `category`, and the value of
`rating`. The `previously-shown` element adds `previously_shown: true`.
Episode numbers can differ for consecutive listings of the same subtitle.
Preserve the guide's values even when they look unusual.

A valid channel list with no programmes returns all selected stations
as gaps, no `latest_data` and an explicit unknown schedule notice. These
lists are never cached. Empty documents, structural errors, upstream
failures and wholly unusable records are errors.

Isolated invalid channels, programmes and unreadable subtitles are counted
in `skipped_count` and identified in `skipped_records` across the city file.
Blank subtitles are treated as absent. Nested or ambiguous subtitles are
skipped without losing the programme's valid title and times. For overlapping
programmes on one service, retain the earliest finish first to keep the
most non-overlapping listings. Report the conflicts as skips. A selected
channel gap or any skip sets `partial_coverage`. If a record or subtitle
was skipped and no matches remain, the search fails as inconclusive.

The 12-hour cache in `$XDG_CACHE_HOME/au-tv-guide` (default
`~/.cache/au-tv-guide`) stores only channel identifiers, numbers and
names, programme times, titles and the optional fields above with source
URL and retrieval time. Ignore invalid, title-only or expired caches.
Guides with skipped records or subtitles are never cached. No descriptions, images
or user queries are saved.

`perth.xml` contains trimmed Perth channel metadata and two starts.
`perth-wtv.xml` is trimmed from https://xmltv.net/xml_files/Perth.xml
on 2026-12-26 UTC. WTV (44) had no programmes among 10,080 across 43
channels. The fixture retains WTV and channel 200's full local day
of 2026-12-27, including the programme spanning midnight.
Run scripts/test_contract.py offline and scripts/smoke_test.py live.
