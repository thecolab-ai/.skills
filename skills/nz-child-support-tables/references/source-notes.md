# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/child-support/how-much-you-might-get-or-pay/child-age-and-spending-levels
- Data licence: Crown copyright, CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The current annual schedule is present in HTML without choosing an income.
For each age group join the six option values to the corresponding
data-attr-vignette-conditional-text identifiers. Verify contiguous ranges,
all three child count headings, matching dollar thresholds and the two
age labels. Both groups must have matching, contiguous income ranges and readable data before local filtering. A damaged expenditure row is skipped with its age and band. A changed schedule structure fails verification. Totals count age and income rows before omissions. Each complete row has three published expenditure strings unless a single child count column is requested.
Warn on an expired schedule or an update older than 450 days. Reject future schedules and updates. No assessment, income interpretation or archive lookups.

The offline fixture trims IRD markup to the two groups, dates and
mixed-age markers. © Crown copyright, Inland Revenue, CC BY 4.0.
