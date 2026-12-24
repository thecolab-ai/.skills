# Evening viewing

Primary source: https://www.penguins.co.nz/visit/evening-viewing/
Authentication: none
Last verified: 2026-12-23

Read the entry terms, both ticket tables and the homepage sequentially.
Each page is unpaged. No date picker, booking site or seasonal image parsing.
The homepage Latest Stats component publishes its ISO update in UTC.
Withhold both figures for an absent, future or older-than-24-hours stamp.
Withhold a single figure when the viewing page and homepage disagree.
A timestamp only describes the stats block. Price validity is unknown.

Return one experience with decimal NZD strings by stand and ticket label,
the update in meta.latest_data when readable, source links, UTC retrieval,
price count, paging flag and skipped details. Unknown or duplicate labels,
withdrawn headings, changed tables and damaged values give a partial result. Trimmed fixtures
keep source structure with sample values. No caching.

Exit 2 on invalid input, 4 on block or rate limit, 5 on other network failures
and 6 if page identity, terms or all figures cannot be verified.
