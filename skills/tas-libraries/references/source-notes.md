# Source notes

- Primary owner: Libraries Tasmania
- Primary source: https://libraries.tas.gov.au/locations/
- Declared outbound hosts: libraries.tas.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read only the main article list. Navigation repeats the locations. Branch identifiers come from the public links. A branch must match its canonical URL and include an address and all seven weekdays. The separate Christmas and New Year bulletin must list consecutive dates with matching weekdays, its named locations and the other-location rule. All are single pages with no published refresh interval. No cache.

Exit 2 indicates invalid arguments or a missing branch. Exit 4 indicates blocked or rate-limited access, 5 a fetch failure and 6 an unverified page. With `--json`, report errors from `error.message` and respect any `retry_after`.

[Government terms](https://www.tas.gov.au/codi) restrict reuse to attributed non-commercial use unless separately authorised. The fixture uses synthetic values in the observed markup.
