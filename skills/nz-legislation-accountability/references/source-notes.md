# Source notes

- Primary owner: Department of Internal Affairs, Ministry of Health and the Treasury
- Primary source: https://www.dia.govt.nz/Resource-material-Regulatory-Impact-Statements-Consistency-Accountability-Statements-and-related-documents
- Declared outbound hosts: www.dia.govt.nz,www.health.govt.nz,www.treasury.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

| Agency | Address | What it holds |
|---|---|---|
| DIA | https://www.dia.govt.nz/Resource-material-Regulatory-Impact-Statements-Consistency-Accountability-Statements-and-related-documents | whole list: 6 subjects, 15 PDFs |
| Health | https://www.health.govt.nz/regulation-legislation/our-legislation/regulatory-documents | 15 newest of 73 regulatory documents, 4 of them accountability documents |
| Treasury | https://www.treasury.govt.nz/publications/legislation/consistency-accountability-statements | recent list: 3 laws, 6 documents |

Counts are from 2026-12-30. All ten Health and Treasury document pages were read that day.

## Limits set by the sites

- Health's robots.txt disallows the listing with a query string, so its further pages and filters are not used.
- The Treasury's robots.txt disallows `/publications/search`, where its full list is.
- DIA's robots.txt disallows PDFs. Links are returned, files are never fetched.

## Layout facts the parser relies on

- DIA: an index at the top gives each subject and month, and links to a named anchor. Document links follow the
  anchor. One heading is empty with its title beside it, so the index supplies the subject name. "Consistency of
  Accountability Statement" is a misprint for the usual title.
- Health: `article` items with a type label. Two documents of one law share a title. Regulatory impact
  statements and similar types are counted in `other_document_types`, not returned.
- Treasury: `h3.slat__title` links with a type and an issue date. Its analysis pages carry only a file.
- The regulatory number (REG-1929) is on Health and Treasury document pages, not in any list. One Treasury page
  has none.

Fixtures are trimmed copies of the pages. Officials' names are replaced.
