# Source notes

- Primary owner: Department of Internal Affairs
- Primary source: https://catalogue.data.govt.nz/dataset/class-4-gambling-venue-and-gaming-machine-numbers-quarterly-lists
- Data licence: Unspecified in catalogue, see DIA copyright in SKILL.md
- Declared outbound hosts: catalogue.data.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The [DIA dashboard](https://www.dia.govt.nz/gambling-statistics-gmp-dashboard)
links the catalogue and defines the counts as at quarter end. Use the
public dataset HTML and latest XLSX only. Match visible resources against
the JSON-LD publisher, dataset, distribution, titles and latest download link. Wait ten seconds between
requests. The source returned an access challenge on a cloud network.

Choose the maximum quarter in the complete resource list, independent of
order. Reject future dates and warn for lists more than 185 days old to allow for
quarterly publication lag. The resource name and filename identify the
quarter, not the catalogue modification date. Check download size, sheet,
dimensions, column names, contiguous rows and unique venue numbers.
Skip damaged venue records and all rows sharing a duplicate venue number.
Totals include verified rows only. A changed header or sheet fails the read.
The workbook has no independent reporting date. Licence numbers can be
alphanumeric. The licence field is separate from the venue number.

On verification the September 2026 list matched DIA dashboard totals
(944 venues and 13,598 machines). Fixtures retain catalogue fields and
spreadsheet columns with synthetic venue rows. No cache or authentication.

The NZ catalogue robots.txt excludes /api/ from crawling and asks for 10 seconds between requests, including separate runs.
