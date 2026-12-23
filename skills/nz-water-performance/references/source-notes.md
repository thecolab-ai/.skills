# Source notes

- Primary owner: Water Services Authority - Taumata Arowai
- Primary source: https://catalogue.data.govt.nz/organization/the-water-services-authority
- Data licence: CC BY 4.0 (drinking water report); CC BY 3.0 NZ (network performance)
- Declared outbound hosts: catalogue.data.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-22

## Datasets

Found through the data.govt.nz catalogue, organisation `the-water-services-authority`.
The CLI picks the newest year of each and one zip of CSVs from it.

- <https://catalogue.data.govt.nz/dataset/drinking-water-regulation-report-2025>:
  1,595 supplies, calendar 2025, published 20 September 2026. CC BY 4.0. Rule
  results cover 1,020 council and government supplies.
- <https://catalogue.data.govt.nz/dataset/network-environmental-performance-report-24-25>:
  559 drinking water networks, 336 wastewater networks and 1,126 wastewater consents,
  year to 30 June 2025, published 26 July 2026. CC BY 3.0 NZ. A "provisional"
  release of the same year is ignored.

## Traps

- Network files are padded with blank rows, which are dropped.
- Missing numbers are blank with a separate "Reason not available" column, or `NULL`.
- Watercare has a different provider name in each report, so tables join on supply ID.
- A supply ID is not unique: `OTO001` is both Otorohanga and Waipa, a zone it feeds. They are
  told apart by name, then by supplier, and left unjoined if neither agrees.
- Riverton (`RIV001`) has a row for its river and one for its bores, both with the figures of the
  whole network, so rows with the same council, ID and name count once. A figure that differs
  between them is null, with the reason.
- Column names carry the year ("active in 2025"). A change is a schema error.
- Consent expiry can be text such as `Unlimited`; it is kept in `expiry_text`.
- 239 consent rows have no network ID, or one that is not in the network table, so `plant` is null.
- Free-text comment columns are not returned.
