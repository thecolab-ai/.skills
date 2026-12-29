# Source notes

- Primary owner: Dairy Australia
- Primary source: https://www.dairyaustralia.com.au/industry-reports/hay-and-grain-reports
- Data licence: Copyright Dairy Australia Limited
- Declared outbound hosts: www.dairyaustralia.com.au, assets.dairyaustralia.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Resolve the dated Historical Data XLSX from the public listing for
the chosen report. Require the companion Weekly Insights date and
WEEKLY SUMMARY B7 to match. The workbook supplies dates without
times. Age is checked by Australia/Melbourne calendar day. The 21-day
warning threshold is a heuristic.

Select that date on WEEKLY DATA using Excel's 1900 system. Validate
the delivery and GST note, state, region and variety headers, min/max
and midpoint columns across 12 regions. Ignore changes and graphs.
The summary sheet contains formula errors in some change cells and
can span several varieties with a shared heading. For Central Districts
SA the detailed oats label agrees with section 2.10 of the
[18 December grain report](https://assets.dairyaustralia.com.au/api/public/content/Grain-Report-Weekly-Insights-18-December-2026?v=10816caf).
Entirely blank or N/A triplets give unknown prices. Reject partial
triplets, failed downloads and changed layouts. No fallback to a
previous week.

Hay data from Australian Fodder Industry Association. Grain data
from Bendigo Bank Agribusiness. The test fixture retains structural
labels and link format only. Workbook values in tests are synthetic.
