# Work and Income MAP licence fees

Authentication: none

Last verified: 2026-12-27

Both pages belong to the Ministry of Social Development's guide to
Recoverable Assistance Payments. They are read sequentially without
pagination or credentials.

- [Maximum amount payable](https://map.workandincome.govt.nz/map/income-support/extra-help/recoverable-assistance-payment/maximum-amount-payable-01.html)
  supplies new licence amounts by stage and grouped class, Class 1 re-sit
  amounts, the all-class rescheduling amount and the payment ceiling.
  Some stage cells span several rows. The re-sit table instead spans the
  class cell across stages. Its printed “Leaner” stage is preserved.
- [New driver licences](https://map.workandincome.govt.nz/map/income-support/extra-help/recoverable-assistance-payment/new-driver-licences-01.html)
  gives test coverage and the Class 1 condition. Only the test fee wording
  is extracted. The page has further rules on assistance.

The parser checks each DC.Date.modified value. Warn when prices are over
180 days old or contextual guidance is over 730 days old. These are
conservative checks for old pages. Neither source specifies a refresh
interval. The guide may lag a fee change. Broken tables and missing test
context prevent a price answer. A bad cell skips the expected row or rows
it spans. If two rows claim the same stage and class within a fee table,
both are skipped, including any overlapping grouped row. No verified
match on a damaged schedule returns an error.
Invalid options return 2, access blocks 4,
network failures 5 and schema or page-date failures 6.

The two fixtures trim and reformat HTML from these pages. © Crown,
Ministry of Social Development, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
under the [copyright statement](https://map.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html).
