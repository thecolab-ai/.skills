# Source notes

- Primary owner: WorkSafe New Zealand
- Primary source: https://www.worksafe.govt.nz/laws-and-regulations/electricity-and-gas-gazette-notices/
- Data licence: WorkSafe copyright. "Material may be reproduced free of charge in any format or media without requiring
  specific permission", if accurate, not misleading, and with source and copyright acknowledged. Third-party material is
  excluded. https://www.worksafe.govt.nz/about-us/about-this-site/copyright/
- Declared outbound hosts: www.worksafe.govt.nz (the only host fetched), gazette.govt.nz (printed links only)
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30
- robots.txt disallows `/search`, `/admin/` and `/security/`. None of those are used.

## Pages

| Command | Page | Content when verified |
|---|---|---|
| `notices` | register above, `?start=20`, `40`, `60` | 66 notices, 6 December 2001 to 25 February 2025 |
| `declared` | `/topic-and-industry/electricity/appliances-and-fittings/high-and-medium-risk-products/product-list/` | 40 electrical products, page changed 5 January 2021 |
| `declared` | `/laws-and-regulations/regulations/gas-regulations/declared-articles/` | 1 gas product, page changed 17 December 2018 |

Notice counts when verified: 34 prohibitions, 14 appliance and fitting notices, 8 exemptions, 5 declared articles,
4 urgent instructions, 1 warning sign.

## Behaviour

- The register has 20 entries a page and an irregular order. The next page is in the Show More button's `data-link`.
  All pages are read one at a time and sorted by notice date, then filtered here.
- WorkSafe's own search box returns loose matches (S2068 gave ten rows, four of them right), so it is not used.
- The displayed and machine-readable dates of each notice must agree, and its link must be a Gazette notice. An entry that
  fails is skipped, counted and named, and the answer is marked partial.
- The count WorkSafe displays beside the last page is compared with the entries read. A shortfall is marked partial.
- `gazette_url` is rebuilt from the reference, because some of WorkSafe's links carry stray query text.
- WorkSafe's classification is kept as published. "Prohibition notice" includes corrections, one correction issued in error,
  and withdrawals of approval. "Exemption" and "Declared article" include a few administrative notices.
- `latest_data` is the newest notice date for `notices`, and the page's `dateModified` for `declared`.
