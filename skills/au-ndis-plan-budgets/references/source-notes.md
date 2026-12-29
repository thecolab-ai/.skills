# Source notes

- Primary owner: National Disability Insurance Agency
- Primary source: https://dataresearch.ndis.gov.au/datasets/participant-datasets
- Data licence: CC BY 4.0 with exceptions. Commercial linking requires written permission.
- Declared outbound hosts: dataresearch.ndis.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Use the selected measure's own section, quarter-end date and corresponding
CSV link. The adjacent Participant numbers and plan budgets and Utilisation
of plan budget rules describe annualisation, privacy, rounding and the
six-month support period with payment lag. Use actual CSV labels including
Down Syndrome, which appears separately despite the rules.

Reject future dates and warn on default reports older than 183 days in Australia/Sydney
as a local freshness limit. Validate byte length within 3% of approximate
published MB, trailing newline, schema, reporting dates and national row.
Budget files end with the national row except in June and December 2025,
when three national subtotals follow it in order (CapacityBuilding, Capital,
Core). Require the entire trailer. In utilisation files each named
district except Other repeats with its state and with StateCd ALL.
Compare those entries including percentages to detect incomplete tails.
These checks cannot establish whether individual source rows were omitted.
No independent row count is published. Report up to ten skipped examples.

Header-only exports lack the national row and exit 6. Unresolved matches after skips exit 6.
`--quarter` selects a listed CSV by its month and year. `latest_data` is
the selected report date. Keep the published `SuppClass_Missing` label
in 2025 utilisation data. The March 2025 utilisation export has inconsistent
district pairs. December 2024 is an Excel workbook labelled CSV on the
index. Both fail verification.
Rows occupy a single physical line. A broken quote or wrong date is
reported as a skip so later rows remain readable.

Invalid filters and missing combinations in complete, populated exports exit 2, missing zone data 3,
blocked or limited access 4, network failure 5 and changed data 6.
The fixture is a trimmed extract of both September 2026 releases under the
terms in SKILL.md. © National Disability Insurance Scheme Agency 2013.
