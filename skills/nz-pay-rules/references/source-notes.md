# Source notes

- Primary owner: Employment New Zealand (MBIE) and Inland Revenue
- Primary source: https://www.employment.govt.nz/pay-and-hours/pay-and-wages/minimum-wage/minimum-wage-rates-and-types
- Data licence: Inland Revenue CC BY 4.0; Employment New Zealand Crown copyright, personal or non-commercial use
- Declared outbound hosts: www.employment.govt.nz, www.ird.govt.nz
- Access mode: public-download (HTML pages; no API)
- Authentication: none
- Last verified: 2026-12-22

## Pages

Full addresses are constants at the top of `scripts/cli.py`.

| Command | Pages | Where the dates come from |
|---|---|---|
| minimum-wage | current rates; previous rates 1997 on | sentence "effective from ..."; "In force from" column |
| tax-brackets | tax rates for individuals | heading above each table |
| earners-levy | ACC earners' levy rates | "Year" column; two tables joined on it |
| kiwisaver | 2025 KiwiSaver changes, plus four member pages | sentences, checked against each other |
| student-loan | interest and fees; repaying from wages | "Tax year" column; "For the 2026 tax year" sentence |
| vehicle-rates | one page per income year | year in the address and heading |
| public-holidays | current and next year; 2010 to last year | heading or accordion title above each table |

## Rules the parser applies

- A rate with no published end runs to the end of the current tax year (31 March). The minimum wage is reviewed every
  year, so its rate ends on the 31 March after it started, even if the page has not been updated.
- "n/c" in the 2013 minimum wage row means no change, so the earlier rate is carried into that row.
- If the previous-rates page is missing a year, that year is reported as a gap.
- KiwiSaver rates appear only in sentences. Any change of wording, or a page that disagrees with another, stops with exit 6.
  The 3% row starts on 1 April 2025 because the source does not say when 3% began.
- Weekdays on holiday pages are checked against the calendar. On 22 December 2026 the 2027 table said "Saturday 25 April";
  that date is a Sunday.
- The student loan page still gave the 2026 tax year's threshold on 22 December 2026, well into the 2027 tax year.

## Tests

`tests/fixtures/ird-pages.html` is trimmed from the live Inland Revenue pages. Employment New Zealand's terms are
narrower, so its layouts are rebuilt with made-up rows in `scripts/test_contract.py`.
