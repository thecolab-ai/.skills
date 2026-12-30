# Source notes

- Primary owner: NSW Department of Primary Industries and Regional Development
- Primary source: https://www.dpird.nsw.gov.au/climate_applications/state-seasonal-update/monthly-indicators/seasonal-conditions-and-drought-assessment/combined-drought-indicator-cdi
- Data licence: © State of New South Wales. CC BY 4.0 with exclusions.
- Declared outbound hosts: www.dpird.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The statewide Combined Drought Indicator page and the eleven Local Land
Services pages under Monthly regional breakdown each supply a single
two-period table. One request per lookup. The associated daily chart
files can give different numbers for the same date. The skill reports
only the monthly HTML table. It does not reconcile different series.

Check the region heading, issue month and consecutive column labels.
Reject unfinished months and warn on issues more than 92 days from their
start using Australia/Sydney time. The reporting dates are calendar
dates. `meta.latest_data` is the latest column at its printed precision.
`meta.total` counts categories. The table is not paginated.

The North Coast page can call its first column Non-Drought. The parser
checks each category and flags this header. Individual unreadable
percentages return null with a warning. A column total outside the
rounding allowance of 0.05 percentage points per one-decimal entry
also marks the result partial. No category is inferred or redistributed.
Keep only unambiguous rows when a category is repeated or malformed.
Skip struck-through rows and reject struck-through table headings.
Require a majority of expected categories and a majority of valid rows.
Warn about missing categories and skip total checks on incomplete tables.

scripts/provenance.py supplies the envelope. Invalid inputs exit 2,
blocks and rate limits 4, network failures 5 and source errors 6.
scripts/test_contract.py checks trimmed November 2026 NSW tables
(CC BY 4.0, attribution in SKILL.md). scripts/smoke_test.py runs those
checks before reading the live statewide table.
