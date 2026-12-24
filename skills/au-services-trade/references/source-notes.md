# Source notes

- Primary owner: Australian Bureau of Statistics
- Primary source: https://www.abs.gov.au/statistics/economy/international-trade/international-trade-supplementary-information-calendar-year/latest-release
- Data licence: CC BY 4.0
- Declared outbound hosts: www.abs.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The annual release links two XLSX files under Data downloads. Match the
table number, flow and unit to the release year and workbook contents.
Each file has twelve service categories and one total. Use worksheet
relationships, cell references and the contiguous year headings to read
the selected column. Compare row positions across sheets to catch dropped
entries. The published partner labels include country groups, residual
regions, international organisations and a total.

`latest_data` is the release reference year. `year` is the selected year.
The annual freshness check allows 400 days between releases. Release
dates use Canberra time (Australia/Sydney including daylight saving).
No pagination or caching. Unreadable records are counted and identified by
sheet and row. A failed download or changed workbook structure is an error.

The fixture uses trimmed ABS Table 5 headers, notes and two New Zealand
travel credits. Tests generate the other cells. Attribute ABS under the
copyright terms linked in SKILL.md.
