# Source notes

- Primary owner: Kidney Health Australia
- Primary source: https://kidney.org.au/ways-we-help/find-a-dialysis-unit/
- Data licence: © Kidney Health Australia. Permission or appropriate referencing required.
- Declared outbound hosts: kidney.org.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The map loads [one static JSON array](https://kidney.org.au/wp-content/uploads/dialysis-centre/locations_info.json).
There is no stated update time, expected record count or paging. A broken JSON
download is an error. Omissions in a valid array may be undetectable.
The map presents name, type, address and phone. The file also provides
optional fax numbers. Missing fax values are omitted. An invalid supplied
number is flagged as unknown. Objects with duplicate fields are skipped
and named in the partial result. Suburb, state and postcode
are read from the end of the printed address. Only a four-digit final
component counts as a usable postcode. Preserve the address even if the
postcode is absent or malformed.

The fixture selects public listing fields from Kidney Health Australia’s
[unit guide](https://kidney.org.au/ways-we-help/find-a-dialysis-unit/)
under its [terms](https://kidney.org.au/about-us/terms-conditions/).
