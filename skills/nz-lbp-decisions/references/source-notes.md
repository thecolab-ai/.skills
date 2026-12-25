# Source notes

- Primary owner: Ministry of Business, Innovation and Employment
- Primary source: https://www.lbp.govt.nz/complaints-and-past-decisions/past-complaint-decisions/search/
- Data licence: Crown copyright with source and copyright acknowledgement, subject to exceptions in https://www.lbp.govt.nz/about-us/copyright/
- Declared outbound hosts: www.lbp.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public GET keyword form accepts a CB number. Check the echoed search, shown count, total and every complaint number and BPB citation. Return index labels only. The citation year can differ from the date of the decision. There is no published refresh interval. Blocked requests return code 4.

The fixture uses trimmed decision markup and factual labels with a substituted case number. Source: Licensed Building Practitioners website, Ministry of Business, Innovation and Employment, © Crown copyright. Run scripts/test_contract.py offline and scripts/smoke_test.py for one public search.
