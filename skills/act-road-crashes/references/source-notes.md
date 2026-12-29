# Source notes

- Primary owner: Roads ACT, City and Environment Directorate
- Primary source: https://www.data.act.gov.au/Transport/ACT-Road-Crash-Data/6jn4-m8rx
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Socrata view 6jn4-m8rx stated 2015–2025 on 27 December 2026 despite
additional 2026 rows. Restrict results to the range in the live disclaimer.
Warn after 400 days without an update. Retrieve only
the selected year via the JSON resource. Compare an independent count
query for rows, suburbs and types. Reject a full 10,000-row response,
inconsistent counts or dates outside the query year. Exclude malformed rows
and all copies of repeated identifiers before local filtering. The warning
gives IDs or one-based row numbers for the whole year. The year totals
include these records. An empty selection after skips is unverifiable.

The register uses both “RURAL - MAJURA” and “MAJURA (RURAL)” in 2015.
Treat “Rural X”, “X rural” and “X (rural)” as the same division. The
published “JERRABOMBERRA (RURL)” is also matched by “Jerrabomberra rural”.
Keep bare suburb names separate. Use `--suburb` with `--exact-label` to
disable rural aliases and recover the original per-label breakdowns.
Condition and location flag counts preserve
the published categories. “Not recorded” indicates an absent value.
The fixture retains three 2025 rows including one with no suburb.

The ACT data portal’s robots.txt asks for one second between requests.

The two replies in `empty.json` are the aggregate and rows for 2099 from the live resource. This out-of-range probe checks the response format only. The CLI still enforces published coverage.
