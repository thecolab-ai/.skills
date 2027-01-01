# Public Libraries of New Zealand

- Authentication: none
- Last verified: 2026-12-23
- [Directory](https://loveyourlibrary.org.nz/find-your-local-library), [sitemap](https://loveyourlibrary.org.nz/sitemap.xml/sitemap/SilverStripe-CMS-Model-SiteTree/1) and [terms](https://loveyourlibrary.org.nz/public/terms-of-use).

Read the library array embedded on the public search map. No geocoding,
directions or map tile requests. Check every unique branch URL against
the complete set of branch URLs in the site tree sitemap. A missing link on a damaged map row must still account for
one unmatched sitemap entry. Other coverage differences fail the lookup.
Skip and identify individual invalid pins and bad branch timestamps. If no
match survives a partial read, return a source error. Pass through only
directions links whose destination agrees with the pin. Never fetch them. The sitemap provides page modification dates.
No location verification dates or guaranteed update schedule are supplied.
The fixtures retain the relevant markup with substituted example values.
