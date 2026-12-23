# BNZ source notes

- Authentication: none
- Last verified: 2026-12-23

Each command reads one public page without authentication or caching.

- [Investments](https://www.bnz.co.nz/personal-banking/investments/rates) uses the rates-and-fees and pie-rates-table components. The dated fund performance below them belongs to YouWealth.
- [Home loans](https://www.bnz.co.nz/personal-banking/home-loans/compare-bnz-home-loan-rates) uses compare-rates and lep-table. Column footnotes identify product restrictions.
- [Rapid Save](https://www.bnz.co.nz/personal-banking/everyday-banking/rapid-save) uses the first three data rows of rates-and-fees.

The HTML contains RichTextTable components with HTML-escaped JSON parameters and a separate SmallPrint article. Verify the visible HTML against these components if the headers, term list or footnote references change. The tables have no pagination or stated update schedule.
