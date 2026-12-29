# Source notes

- Primary owner: Jemalong Wool
- Primary source: https://www.jemalongwool.com.au/
- Data licence: Copyright Jemalong Wool Pty Ltd. All rights reserved. AWEX data.
- Declared outbound hosts: www.jemalongwool.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public home page GET, with no client login, weather data or
subscription reports. Match the sale summary immediately followed by
the unpaged Micron Price Guide. Require the no-quote key, distinct
labels bounded by NRI and MCI and all six columns. Where a change is
printed, require agreement with the sale prices. An inconsistent or malformed
row is skipped with its MIC label or row number. `total` includes those
rows. Unverified matches on a partial guide, repeated grades, missing
boundaries and changes to the report structure fail closed. Fixture values are illustrative.

latest_data refers to the sale date. No page refresh time or precise
period for annual comparisons is supplied. Auction breaks can leave
an old report visible. Label sales over 21 days old historical.
