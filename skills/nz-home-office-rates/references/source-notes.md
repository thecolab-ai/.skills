# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/income-tax/income-tax-for-businesses-and-organisations/types-of-business-expenses/using-your-home-for-your-business
- Data licence: © Crown copyright, Inland Revenue, CC BY 4.0 with exceptions
- Declared outbound hosts: www.ird.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The IRD page contains an annual schedule under the square metre option and a trailing empty layout row. The parser checks consecutive year pairs, units and conditions. The schedule must include at least the six verified years ending 2021 through 2026. The fixture retains the schedule and relevant paragraphs with formatting and the formula removed.

The latest listed year must end by the page update date. An annual table can lag the March tax year end. Warn on tables over 480 days past their last listed March end as a local freshness check. This does not guarantee a release date.

One page covers all listed periods. A malformed row is counted in
`total` and identified in `skipped_rows`. If the newest label is unreadable,
`latest_tax_year` is null. A lookup that cannot be verified against a
partial table returns a source error. The general expense notes come
from the household expenses section.

JSON reports total and returned rows. Invalid input or an unlisted year exits 2, blocks 4, network failures 5 and changed data 6. Errors contain empty results.
