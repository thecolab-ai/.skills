# Work and Income MAP licence fees

Authentication: none

Last verified: 2026-12-23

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

The parser checks each DC.Date.modified value. Local staleness limits
are 180 days for prices and 730 days for contextual guidance. These are
conservative checks for old pages. Neither source specifies a refresh
interval. The guide may lag a fee change. A missing page, changed table,
unexpected class combination or unavailable re-sit context prevents
a partial price answer. Invalid options return 2, access blocks 4,
network failures 5 and schema or page-date failures 6.

The two fixtures trim and reformat HTML from these pages. © Crown,
Ministry of Social Development, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
under the [copyright statement](https://map.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html).
