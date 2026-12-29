# Source notes

- Primary owner: Electrolux Australia
- Primary source: https://www.electrolux.com.au/
- Data licence: Electrolux Australia. Personal non-commercial use only. Retain all notices.
- Declared outbound hosts: www.electrolux.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One request to the accessory page. Check its canonical URL and title against the requested code. Require matching model links and labels for every returned row. Omit ambiguous duplicates and damaged rows, identifying each by row number and code when readable. Exit 6 if no verified row remains for the request on an incomplete list. Do not infer model coverage from product descriptions.

Live counts included 65 for STA9GW3 and 29 for EF144A. UMP1 had no verified table. Fixture uses illustrative codes, labels and paths with the observed structure.

A panel without model rows is unverified and exits 6. An absent model on a complete populated list still exits 2.
