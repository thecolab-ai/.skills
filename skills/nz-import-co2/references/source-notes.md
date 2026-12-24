# Source notes

- Primary owner: NZ Transport Agency Waka Kotahi
- Primary source: https://importer.fuelsaver.govt.nz/
- Data licence: NZ Transport Agency Waka Kotahi, all rights reserved
- Declared outbound hosts: importer.fuelsaver.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The public Clean Car estimate tab at [Fuelsaver](https://importer.fuelsaver.govt.nz/)
links to the spreadsheet of CO₂ values of recently imported vehicles.
Read the [tab content](https://importer.fuelsaver.govt.nz/resources/templates/pages/calculator/v-1/body.html)
and follow only the dated Reference-File-of-Vehicles XLSX path on that host.
No form, calculator or sign-in. The footer reserves rights and links to
[Rightcar](https://rightcar.govt.nz/about-this-site#disclaimer). The
[Clean Car Standard documentation](https://www.nzta.govt.nz/vehicles/clean-car-programme/clean-car-standard/information-for-importers-how-the-ccs-works/data-values-and-formulas)
explains the distinction between emissions and target differences.

On verification the filename date was 2026-11-16. Update cadence and
import period are unspecified. Reject future dates and files over 180 days
old as a local freshness check. The Introduction and Descriptions sheets
explain the year, fields and units. Use M (CO₂ 3PWLTP) even when the
test cycle in L differs. Ignore the target, charge and rate columns.

Resolve the requested worksheet through workbook relationships. Read
only B–D, G–J and L–M as data, excluding identifiers. Compare contiguous
row counts to both worksheet dimensions and filter range. Reject changed
headers and missing values even outside the match. The smoke check follows
the dated link discovery only. Full live checks use each documented lookup.
The offline tests rebuild a minimal XLSX from the observed columns with
invented rows, including a zero and two equal groups of displayed values.
