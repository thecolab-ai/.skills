# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/Public_Prices/
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read one directory and select the newest issue for the requested trading
day. Expect yesterday's report from 05:00 AEST, allowing the preceding
day during publication at 04:00. An interval ending at or before 04:00
belongs to the previous calendar date's trading day.

Check the issue timestamp, report trailer and aligned sets of all 1,440
region/interval pairs in DREGION versions 2 and 3. Count them once.
Reject intervention or multiple runs because they can give more than one
value for a price or volume. Return raw APCFLAG and market suspension
indicators. The directory fixture keeps two links and the CSV fixture
keeps two intervals and used fields with a recounted footer. Tests extend
that shape synthetically through the market day boundary.
