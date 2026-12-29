# Kennards Hire NZ

- Source: https://www.kennardshire.co.nz/branch
- Authentication: none
- Last verified: 2026-12-23

Adapted the library's Australian Kennards Hire parser for the separate
New Zealand site. A single GET reads either the sitemap or a branch. Use
the public page's branchValue to match country, link, telephone and trading
hours. The state field can be NZ or a region. Dated exceptions are checked
against printed dates and labels. The specialist and general hire fields
are directory flags. Fixture uses trimmed structure and synthetic details.
