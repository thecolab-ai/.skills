# Source notes

- Primary owner: Access Canberra © Australian Capital Territory
- Primary source: https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/transferring-vehicle-registration-fees
- Data licence: CC BY 4.0
- Declared outbound hosts: www.accesscanberra.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23
Each topic uses one public GET. The [inspection schedule](https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/vehicle-inspection-fees) and transfer schedule each have one table. Validate the title, header IDs, cell associations and Australian July financial year. The source does not promise a fixed update interval. An earlier July schedule carries a warning.

Keep the transfer notice after the table with the rows. A transfer answer without the penalty conditions could misstate what is payable. Retain the entire fee text even when it specifies a location rather than a dollar amount. The fixture trims surrounding markup and whitespace from both public tables under CC BY 4.0.

Use the known July 2026 categories as a coverage check. A partial response retains readable entries. The total counts observed rows, including unreadable ones, plus any shortfall against the expected schedule size. Missing or renamed categories appear separately in `unconfirmed_categories` by expected label prefix. A blank label can leave a category unconfirmed without adding another row. Ignore fees embedded in script or style elements.

Access Canberra robots.txt asks for at least 20 seconds between requests.
