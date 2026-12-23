# Source notes

- Primary owner: Energy Efficiency and Conservation Authority (EECA)
- Primary source: https://www.eeca.govt.nz/co-funding-and-support/products/warmer-kiwi-homes-programme/products-approved-for-funding/
- Data licence: EECA states all rights reserved in the primary source footer.
- Declared outbound hosts: www.eeca.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Discover the dated XLSX from the Warmer Kiwi Homes list on every run. Compare its file date to the month on Instructions. Return stored cell values only. Never run formulas or follow external workbook links.

Read consecutive rows between the header and Notes, including rows outside Excel's formatted table. The December 2026 Wall sheet included a product in row 28 after its table ended at 27. Reject gaps, unfamiliar flags or headers, and missing explanatory notes. Normalise floating-point artefacts only at three or fewer decimal places.

The offline fixture uses a trimmed index link, headers and two factual rows with a synthetic note. The test rebuilds a small XML archive locally. Run scripts/test_contract.py offline and scripts/smoke_test.py for a live list.
