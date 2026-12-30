# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/income-tax/withholding-taxes/resident-withholding-tax-rwt/using-the-right-rwt-tax-rate
- Data licence: Crown copyright, CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public HTML GET. Match IRD’s period headings to both table captions and
check five contiguous income bands in each. Identify and omit a damaged
band or both sides of an inconsistent boundary. Do not extrapolate across
gaps. Changes to required captions, row counts or rate conditions fail.
The joint account notes omit worked examples. The fixture adapts those notes. Preserve the thresholds, percentage
strings and accompanying conditions, normalising whitespace. The fixture
excerpts the two tables, related text and page update under the
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright).

The page update is independent of the dates in the tables. Reject updates in
the future. Warn on updates over 365 days old and upcoming tables. Exit 2
for invalid options, 4 for blocks or rate limits, 5 for other network errors,
and 6 for changed markup, missing conditions or suspect dates.
