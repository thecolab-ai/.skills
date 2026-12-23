# RFS district feed

Primary source: https://www.rfs.nsw.gov.au/feeds/fdrTobanRSS.xml

Authentication: none

Last verified: 2026-12-23

The XML map lacks a date. The RSS version gives a channel `pubDate`
(`meta.latest_data`) and labelled fields in each item description.
Today is the Sydney calendar date at publication. Tomorrow follows by one
calendar day. UTC retrieval time is separate. Sydney time defines the feed
day even for districts where clocks differ.

A single non-paged channel must contain regions 1 through 21 exactly once.
The CLI checks every item before filtering. The fixture retains the channel
title, publication date, copyright, district titles and descriptions from
NSW RFS (credit and CC BY 4.0 link in SKILL.md), omitting RSS housekeeping.

JSON returns `meta` and `results`. Error exits include 2 for bad input,
3 for missing time zone data, 4 for blocks or throttling, 5 for network
failures and 6 for malformed, incomplete, future or previous-day data.
No available snapshot means the ratings and bans are unknown.
