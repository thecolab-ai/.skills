# Source notes

- Primary owner: Takeovers Panel
- Primary source: https://www.takeovers.govt.nz/transactions/transactions-register
- Data licence: Crown copyright, CC BY 4.0 unless otherwise indicated
- Declared outbound hosts: www.takeovers.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The register's public page fetches [/fetch](https://www.takeovers.govt.nz/transactions/transactions-register/fetch)
as one JSON object. The CLI applies filters locally. It checks for the three
expected arrays. There is no separate total, update timestamp or pagination
advertised. `paging_complete` describes this response only. The Panel says
historical entries and permission to post some documents are still outstanding.

`latest_data` is the maximum readable transaction date before filtering.
For example, the [Smartpay entry](https://www.takeovers.govt.nz/transactions/transactions-register/smartpay-holdings-limited-2025)
uses its meeting date and the [Rakon entry](https://www.takeovers.govt.nz/transactions/transactions-register/rakon-limited-2026)
uses the offer commencement date. Retrieval time is UTC. The CLI does not
fetch individual pages or documents. The fixture is a trimmed, reformatted
excerpt from the Takeovers Panel register under CC BY 4.0.
