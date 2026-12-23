# Source notes

- Primary owner: ASB Bank Limited
- Primary source: https://www.asb.co.nz/kiwisaver/unit-prices.html
- Data licence: ASB Bank Limited, no open licence identified
- Declared outbound hosts: www.asb.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public pages embed /iFrames/investmentPerformance.asp (KiwiSaver)
and /iFrames/latest_unit_prices.asp (Investment Funds). Read the default
GET only. Both paths are disallowed by robots.txt. Check permission first.
The fixtures retain trimmed table and selector structure with invented
fund names and illustrative prices.

Require a default date of today or yesterday in Pacific/Auckland, allowing
for midnight rollover. The seven KiwiSaver rows have individual dates.
latest_data is the newest usable price date. Suppress zero prices and
dates over ten calendar days old as a conservative check for delayed
updates. The second frame omits valuation dates and some closing row tags.
Read the eight name and price pairs between the two scheme headings,
excluding its undated KiwiSaver section. Missing dates always imply partial
data. No paging or cache. Retrieval time is UTC.
