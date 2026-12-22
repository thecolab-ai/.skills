# Source notes

- Primary owner: Ministry of Business, Innovation and Employment
- Primary source: https://www.mbie.govt.nz/building-and-energy/energy-and-natural-resources/energy-statistics-and-modelling/energy-statistics/weekly-fuel-price-monitoring
- Data licence: CC BY 4.0
- Declared outbound hosts: www.mbie.govt.nz, catalogue.data.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-22

## Files

- Weekly prices: `https://www.mbie.govt.nz/assets/Data-Files/Energy/Weekly-fuel-price-monitoring/weekly-table.csv`,
  2.9 MB, weekly from 23 April 2004. Columns `Week, Date, Fuel, Variable, Value, Unit, Status`.
  Answers overseas. MBIE's web pages show a bot challenge; the file does not.
- Fuel stocks: three CSVs in the data.govt.nz dataset
  <https://catalogue.data.govt.nz/dataset/weekly-fuel-stock-updates>, weekly from 8 March 2026.
- Licence: CC BY 4.0 on `weekly-fuel-price-monitoring` and `weekly-fuel-stock-updates` on data.govt.nz.

## Checks the CLI makes

- Adjusted retail price must equal price excluding tax plus taxes, ETS and GST
  (true for all 1,182 weeks to 11 December 2026). If not, the command fails.
- Importer cost plus margin equals the before-tax price from 8 January 2010. In
  earlier years it differs by up to 14 cents.
- Each stock date must have all three categories: in-country, on water within the
  EEZ, and on water outside it.
- The margin pause and method change are from MBIE's web pages as quoted in search
  results; the pages themselves could not be opened.
