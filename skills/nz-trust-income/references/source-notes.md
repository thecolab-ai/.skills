# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/trusts-and-estates-statistics/income-of-trusts-and-estates-statistics-datasets
- Data licence: CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

- Page: "Income of trusts and estates statistics datasets", which links one workbook,
  `trusts-and-estates-statistics-spreadsheet.xlsx`. The link's `modified=` stamp (UTC)
  gives `released`.
- Licence: CC BY 4.0, https://www.ird.govt.nz/about-us/tax-statistics/licensing.
  `robots.txt` does not bar these paths.
- The research for this skill used Figure.NZ's copy, which ends at March 2024. Inland
  Revenue's own file runs to March 2025 and revises 2022 to 2024.

- Checked against Inland Revenue's web pages for 2025: 233,000 returns, $14.5 billion of income,
  $6.7 billion of it trustee income, $7.9 billion beneficiary income, 46 and 54 percent.

## Layout

Sheet "Table - Trust and estates": one row per tax year, headings spread over five rows
under three groups (number filing, amount in millions, percent). The skill joins the
heading rows and finds columns by their words. `n.a.` is given as null. The shares are
stored as fractions; the skill gives them as percentages, rounded to whole numbers in the
source. The last column marks a year `R` (revised) or `New`.

For each year the sources must add up to the total, and so must trustee and beneficiary
income; otherwise the answer is refused.

## From the explanatory notes in the workbook

- "Trustee income is recorded net of trust expenses and losses claimed following a revision
  to the format of the IR6 return in 2009, grossed up to include any associated imputation
  credits."
- "Prior to 2020 this field also included net rental income from both residential and
  non-residential properties. From 2020 onwards most residential rental income is separately
  reported and is no longer included as net business income."
- Other income includes "partnerships, estates, trusts, look through companies, Māori
  Authority distributions, overseas income, and taxable property sales/disposals".
